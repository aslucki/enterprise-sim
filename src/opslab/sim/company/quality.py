"""Quality: the complaints desk, nonconformity reports, corrective actions, and how closely things are inspected."""

from datetime import timedelta

import simpy

from opslab.sim.calendar import working_day_from
from opslab.sim.interface import OrderMail, WorkOrder

NCR_SCRAP_SHARE = 0.03  # a work order with more scrap than this gets a nonconformity report


class Quality:
    def __init__(self, company):
        self.company, self.kernel = company, company.kernel
        self.products = {p.id: p for p in company.enterprise.products}
        self.parts = {p.id: p for p in company.enterprise.parts}
        self.customers = {c.id: c for c in company.enterprise.customers}
        self.engineers = simpy.PriorityResource(self.kernel.env, company.policy.quality_engineers)
        self.investigated: set[str] = set()  # lines and suppliers with a corrective action asked for and not closed
        self.inbox: list[OrderMail] = []  # what customers sent and the desk has not read yet
        self.waiting_complaints: dict[str, dict] = {}  # received, not yet opened in the books
        self.suspects: dict[str, list[tuple[str, str]]] = {}  # work order: (part, lot) that carried defects

    # Inspection

    def incoming_detection(self, supplier: str) -> float:
        rules = self.company.policy
        return rules.containment_detection if supplier in self.investigated else rules.incoming_detection

    def final_detection(self) -> float:
        return self.company.policy.final_detection

    def work_finished(self, work: WorkOrder, used: dict, scrap: int) -> None:
        self.suspects[work.id] = [(p, lot) for p, taken in used.items() for lot, _, share in taken if share]
        if scrap > NCR_SCRAP_SHARE * work.qty:
            target = self._suspect(self.suspects[work.id], work.product)
            self.nonconformity("final inspection", work.id, work.product, scrap, self.suspects[work.id], target)

    # Causes

    def _suspect(self, lots: list, product: str) -> str:
        """Where quality would look first: the supplier of a defective part that went in, else the line."""
        return self.parts[lots[0][0]].supplier if lots else self.products[product].line

    def corrective_action(self, target: str, reference: str, priority: int) -> None:
        """Ask for the cause on a line or at a supplier to be found and removed, unless that is already asked for."""
        rules, kernel = self.company.policy, self.kernel
        if not rules.corrective_actions or target in self.investigated:
            return
        self.investigated.add(target)
        case, asked, chance = kernel.next_id("CA"), kernel.now, kernel.chance["actions"]

        def work():
            with self.engineers.request(priority=priority) as engineer:
                yield engineer
                kernel.emit("corrective action opened", case, "quality", target=target, reference=reference,
                            asked=asked)  # fmt: skip
                days = round(chance.randint(*rules.action_days) / self.company.people.cover["quality"])
                day = working_day_from(kernel.now.date() + timedelta(days=days))
                yield kernel.until(kernel.moment(day, 14, stream="actions"))
                result, station = self.company.plant.investigate(target, rules.action_success)
                self.investigated.discard(target)
                kernel.emit("corrective action closed", case, "quality", target=target, station=station,
                            result=result)  # fmt: skip

        kernel.env.process(work())

    def nonconformity(
        self, source: str, reference: str, item: str, qty: int, lots: list, target: str, supplier: str = ""
    ) -> None:
        """Block, decide, record the cause. Parts rejected at the door also go back to the supplier."""
        kernel = self.kernel
        chance = kernel.chance["timing"]
        opened = kernel.now + timedelta(minutes=chance.randrange(15, 90))
        case = kernel.next_id("NC")
        cause = f"defective parts from {lots[0][1]}" if lots else "line process"
        closed = kernel.moment(working_day_from(opened.date() + timedelta(days=chance.randint(4, 20))), 14)
        returned = kernel.moment(working_day_from(opened.date() + timedelta(days=chance.randint(3, 4))), 12)

        def open_report():
            kernel.emit("nonconformity opened", case, "quality", source=source, reference=reference, item=item,
                        qty=qty)  # fmt: skip
            self.corrective_action(target, case, 1 if source == "final inspection" else 2)
            if supplier:
                cause_here = f"defective lot from {supplier}"
                kernel.later(returned, lambda: kernel.emit("rejected parts returned", case, "logistics", item=item,
                                                           qty=qty, purchase=reference))  # fmt: skip
            else:
                cause_here = cause
            kernel.later(closed, lambda: kernel.emit("nonconformity closed", case, "quality", cause=cause_here))

        kernel.later(opened, open_report)

    # Complaints

    def complaint_received(self, case: str, facts: dict, terms: dict) -> None:
        oem = self.customers[facts["customer"]].segment == "oem"
        self.waiting_complaints[case] = {"facts": facts, "oem": oem} | terms
        rules, chance = self.company.policy, self.kernel.chance["clerk"]
        late, overlooked = chance.random(), chance.random()
        days = chance.randint(*rules.order_late_days)
        due = self.kernel.now.date()
        for _ in range(days if late < rules.order_late else 0):
            due = working_day_from(due + timedelta(days=1))
        self.inbox.append(OrderMail(case, self.kernel.now, due, overlooked < rules.order_overlooked))

    def complaint_chased(self, case: str) -> None:
        due = working_day_from(self.kernel.now.date() + timedelta(days=1))
        self.inbox.append(OrderMail(case, self.kernel.now, due, False))

    def read_complaints(self) -> None:
        today = self.kernel.now.date()
        waiting = [m for m in self.inbox if m.due <= today]
        for mail in waiting:
            self.inbox.remove(mail)
        if waiting:
            self.kernel.env.process(self._handle(waiting))

    def _handle(self, messages: list[OrderMail]):
        chance = self.kernel.chance["clerk"]
        for message in messages:
            yield self.kernel.env.timeout(chance.randrange(3, 12))
            self.kernel.emit("order mail read", message.case, "quality", written=message.written,
                             overlooked=message.overlooked, desk="quality")  # fmt: skip
            asked = self.waiting_complaints.get(message.case)
            if message.overlooked or asked is None:
                continue
            yield self.kernel.env.timeout(chance.randrange(5, 20))
            del self.waiting_complaints[message.case]
            self._enter(message.case, asked)

    def _enter(self, case: str, asked: dict) -> None:
        """Quality opens the complaint in the books: only now is it looked into and the clock to the answer runs."""
        facts, kernel = asked["facts"], self.kernel
        self.company.customers.acknowledge_complaint(case)
        kernel.emit("complaint entered", case, "quality", **facts)
        suspects = [s for work in facts["work_orders"] for s in self.suspects.get(work, [])]
        # Car makers ask for an 8D report on every complaint; it comes before everything else.
        if asked["oem"]:
            self.corrective_action(self._suspect(suspects, facts["product"]), case, 0)

        def close():
            self.company.finance.claim_accepted(asked["cost"])
            cause = f"defective parts from {suspects[0][1]}" if suspects else "line process"
            kernel.emit("complaint closed", case, "quality", cause=cause, cost=round(asked["cost"], 2))

        closing = working_day_from(kernel.now.date() + timedelta(days=asked["span"]))
        kernel.later(kernel.moment(closing, 15), close)
