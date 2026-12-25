import {
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import data from "./data.json";
import mail from "./mail.json";
import { Appear, Box, C, Scene } from "./ui";

const { company } = data;
const millions = (eur: number) => (eur / 1e6).toFixed(0);
const day = (iso: string) =>
  new Date(iso.slice(0, 10)).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
const row: React.CSSProperties = {
  display: "flex",
  gap: 40,
  alignItems: "stretch",
};

export const Title = () => (
  <Scene title="">
    <Appear at={0.2} style={{ fontSize: 112, fontWeight: 800 }}>
      Enterprise Operations Lab
    </Appear>
    <Appear
      at={0.9}
      style={{ fontSize: 52, color: C.muted, marginTop: 32, maxWidth: 1400 }}
    >
      A simulated manufacturer you can run, disrupt and redesign
    </Appear>
    <Appear at={1.8} style={{ fontSize: 34, color: C.muted, marginTop: 80 }}>
      All companies, people and figures are invented.
    </Appear>
  </Scene>
);

export const Company = () => {
  const stats = [
    [`${company.people}`, "employees"],
    [`€${millions(company.revenue)}M`, "planned yearly revenue"],
    [`${company.lines}`, "assembly lines"],
    [`${company.suppliers}`, "suppliers"],
  ];
  const names: Record<string, string> = {
    oem: "Carmaker",
    b2b: "Other business",
    own: "Own products",
  };
  const total = Object.values(company.segments).reduce((a, b) => a + b, 0);
  return (
    <Scene
      title={company.name}
      note={`Makes actuators and small drives: ${company.products} products, one plant in Poland`}
    >
      <div style={row}>
        {stats.map(([value, label], i) => (
          <Appear key={label} at={0.6 + i * 0.35} style={{ flex: 1 }}>
            <Box>
              <div style={{ fontSize: 96, fontWeight: 800 }}>{value}</div>
              <div style={{ fontSize: 34, color: C.muted }}>{label}</div>
            </Box>
          </Appear>
        ))}
      </div>
      <Appear at={2.4} style={{ marginTop: 90 }}>
        <div style={{ fontSize: 36, marginBottom: 20 }}>
          Where the revenue comes from
        </div>
        <div style={{ display: "flex", gap: 4 }}>
          {Object.entries(company.segments).map(([key, value]) => (
            <div key={key} style={{ width: `${(value / total) * 100}%` }}>
              <div
                style={{ height: 36, background: C.blue, borderRadius: 4 }}
              />
              <div style={{ fontSize: 34, marginTop: 14 }}>
                {names[key]} {Math.round((value / total) * 100)}%
              </div>
            </div>
          ))}
        </div>
      </Appear>
    </Scene>
  );
};

export const TwoHalves = () => {
  const half = (title: string, subtitle: string, items: string[]) => (
    <Box style={{ flex: 1 }}>
      <div style={{ fontSize: 60, fontWeight: 700 }}>{title}</div>
      <div style={{ fontSize: 32, color: C.muted, margin: "8px 0 30px" }}>
        {subtitle}
      </div>
      {items.map((item) => (
        <div key={item} style={{ fontSize: 40, lineHeight: 1.7 }}>
          {item}
        </div>
      ))}
    </Box>
  );
  return (
    <Scene
      title="Two halves, kept apart"
      note="What happens, and what the company knows and decides"
    >
      <div style={{ ...row, alignItems: "center" }}>
        <Appear at={0.5} style={{ flex: 1, display: "flex" }}>
          {half("The world", "holds the truth, with chance in it", [
            "Customers order and complain",
            "Suppliers ship late or stop",
            "Machines break down",
            "People fall ill and leave",
          ])}
        </Appear>
        <Appear at={1.8} style={{ fontSize: 90, color: C.muted }}>
          ⇄
        </Appear>
        <Appear at={1.2} style={{ flex: 1, display: "flex" }}>
          {half("The company", "sees only its records and mail", [
            "Sales takes orders",
            "Planning releases work",
            "Purchasing buys and chases",
            "Warehouse, quality, finance",
          ])}
        </Appear>
      </div>
    </Scene>
  );
};

export const Systems = () => {
  const systems = [
    ["ERPNext", "orders, stock, production, accounts"],
    ["E-mail", "customers and suppliers write"],
    ["OpenMES", "shop-floor execution, one line"],
    ["Historian", "machine signals over time"],
    ["SCADA", "live view of the line"],
    ["3D line", "Open Industry Project"],
  ];
  return (
    <Scene
      title="It runs on real software"
      note="Not mock-ups: the company's records live in these systems"
    >
      <div
        style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 40 }}
      >
        {systems.map(([name, what], i) => (
          <Appear key={name} at={0.4 + i * 0.3}>
            <Box style={{ height: 220 }}>
              <div style={{ fontSize: 56, fontWeight: 700 }}>{name}</div>
              <div style={{ fontSize: 34, color: C.muted, marginTop: 16 }}>
                {what}
              </div>
            </Box>
          </Appear>
        ))}
      </div>
    </Scene>
  );
};

export const Screen: React.FC<{ file: string; title: string }> = ({
  file,
  title,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  return (
    <Scene title={title}>
      <div
        style={{
          height: 790,
          overflow: "hidden",
          border: `2px solid ${C.rule}`,
          borderRadius: 16,
          alignSelf: "center",
          aspectRatio: "16 / 9",
        }}
      >
        <Img
          src={staticFile(file)}
          style={{
            width: "100%",
            scale: interpolate(frame, [0, durationInFrames], [1, 1.16]),
            transformOrigin: "50% 0%",
          }}
        />
      </div>
    </Scene>
  );
};

export const Mail = () => (
  <Scene
    title="Much of what matters arrives as text"
    note="A supplier announces a later delivery, in its own words"
  >
    <Appear at={0.6} style={{ alignSelf: "center", width: 1500 }}>
      <Box>
        <div style={{ fontSize: 32, color: C.muted }}>From: {mail.from}</div>
        <div style={{ fontSize: 34, fontWeight: 700, margin: "8px 0 20px" }}>
          {mail.subject}
        </div>
        <div style={{ fontSize: 34, lineHeight: 1.45, whiteSpace: "pre-wrap" }}>
          {mail.body.replace(/\r/g, "")}
        </div>
      </Box>
    </Appear>
    <Appear at={4} style={{ fontSize: 34, textAlign: "center", marginTop: 28 }}>
      Until someone reads it and updates the order, the company believes the old
      date.
    </Appear>
  </Scene>
);

export const Journey = () => {
  const steps = data.journey;
  const first = (activity: string) =>
    steps.find((s) => s.activity === activity)!;
  const last = (activity: string) =>
    [...steps].reverse().find((s) => s.activity === activity)!;
  const at = (iso: string) => `${day(iso)}, ${iso.slice(11, 16)}`;
  const list = [
    [
      `${day(first("purchase order sent").time)} to ${day(last("goods received").time)}`,
      "Parts ordered and received",
    ],
    [
      `from ${day(first("production started").time)}`,
      "Production starts, on the carmaker's forecast",
    ],
    [
      at(first("sales order received").time),
      "The customer's order arrives by mail",
    ],
    [at(first("sales order entered").time), "A clerk enters it"],
    [at(last("production finished").time), "Last batch finished"],
    [at(first("goods shipped").time), "Shipped"],
    [at(first("sales invoice issued").time), "Invoiced"],
  ];
  return (
    <Scene
      title="Follow one order"
      note={`One of ${data.events.toLocaleString("en-GB")} timed events in a simulated year`}
    >
      {list.map(([when, what], i) => (
        <Appear
          key={what}
          at={0.6 + i * 1.2}
          style={{
            display: "flex",
            alignItems: "center",
            gap: 36,
            height: 100,
          }}
        >
          <div
            style={{
              width: 460,
              textAlign: "right",
              fontSize: 38,
              color: C.muted,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            {when}
          </div>
          <div
            style={{
              width: 28,
              height: 28,
              borderRadius: 14,
              background: C.blue,
            }}
          />
          <div style={{ fontSize: 46 }}>{what}</div>
        </Appear>
      ))}
    </Scene>
  );
};

export const Disruption = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const [W, H, L, B] = [1680, 640, 130, 60];
  const time = (iso: string) => Date.parse(iso);
  const t0 = time(data.stock[0][0] as string);
  const t1 = time(data.stock[data.stock.length - 1][0] as string);
  const top =
    Math.ceil(
      Math.max(
        ...[...data.stock, ...data.buffered].map((d) => d[1] as number),
      ) / 2e5,
    ) * 2e5;
  const x = (iso: string) => L + ((time(iso) - t0) / (t1 - t0)) * (W - L - 20);
  const y = (v: number) => (H - B) * (1 - v / top) + 10;
  const shown = interpolate(frame, [fps, 9 * fps], [0, W], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const path = (series: (string | number)[][]) =>
    series
      .map(([d, v], i) => `${i ? "L" : "M"}${x(d as string)},${y(v as number)}`)
      .join(" ");
  const months = ["01", "03", "05", "07", "09", "11"];
  return (
    <Scene
      title="Then the only motor supplier stops"
      note="Micro motors in stock, 2026, one simulated run"
    >
      <div style={{ display: "flex", gap: 50, fontSize: 34, marginBottom: 20 }}>
        <span>
          <b style={{ color: C.blue }}>━ </b>As today (2 weeks of safety stock)
        </span>
        <span>
          <b style={{ color: C.orange }}>━ </b>6 weeks of motors
        </span>
      </div>
      <svg width={W} height={H} style={{ fontSize: 30, fill: C.muted }}>
        <rect
          x={x(data.outage[0])}
          y={10}
          width={x(data.outage[1]) - x(data.outage[0])}
          height={H - B}
          fill={C.panel}
        />
        <text x={x(data.outage[0]) + 14} y={46} fill={C.text}>
          Supplier not delivering
        </text>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line
              x1={L}
              x2={W - 20}
              y1={y(top * f)}
              y2={y(top * f)}
              stroke={C.rule}
            />
            <text x={L - 16} y={y(top * f) + 10} textAnchor="end">
              {(top * f) / 1000}k
            </text>
          </g>
        ))}
        {months.map((m) => (
          <text key={m} x={x(`2026-${m}-04`)} y={H - 8}>
            {day(`2026-${m}-01`).split(" ")[1]}
          </text>
        ))}
        <clipPath id="reveal">
          <rect x={0} y={0} width={shown} height={H} />
        </clipPath>
        <g
          clipPath="url(#reveal)"
          fill="none"
          strokeWidth={5}
          strokeLinejoin="round"
        >
          <path d={path(data.stock)} stroke={C.blue} />
          <path d={path(data.buffered)} stroke={C.orange} />
        </g>
      </svg>
    </Scene>
  );
};

export const Experiment = () => {
  const frame = useCurrentFrame();
  const rowOpacity = (i: number) =>
    interpolate(frame, [30 + i * 30, 45 + i * 30], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
  const cell: React.CSSProperties = {
    padding: "20px 20px",
    textAlign: "right",
    borderBottom: `2px solid ${C.rule}`,
  };
  const name: React.CSSProperties = {
    ...cell,
    textAlign: "left",
    whiteSpace: "nowrap",
  };
  return (
    <Scene
      title="Try an answer, measure the result"
      note="The same supplier stop, average of 20 simulated runs"
    >
      <table
        style={{
          borderCollapse: "collapse",
          fontSize: 46,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        <thead>
          <tr style={{ fontSize: 34, color: C.muted }}>
            <th style={name}>Safety stock</th>
            <th style={cell}>Carmaker orders on time</th>
            <th style={cell}>Profit after holding cost*</th>
            <th style={cell}>Average stock</th>
          </tr>
        </thead>
        <tbody>
          {data.experiment.map((r, i) => (
            <tr key={r.label} style={{ opacity: rowOpacity(i) }}>
              <td style={name}>{r.label}</td>
              <td style={cell}>{(r.on_time_oem * 100).toFixed(0)}%</td>
              <td style={cell}>
                €{Math.round(r.profit_after_holding / 1000)}k
              </td>
              <td style={cell}>€{(r.stock / 1e6).toFixed(1)}M</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Appear at={5} style={{ fontSize: 44, marginTop: 40 }}>
        Stocking only the motors gets almost the same deliveries for much less
        money.
      </Appear>
      <Appear at={6} style={{ fontSize: 30, color: C.muted, marginTop: 20 }}>
        *Holding stock assumed to cost 20% of its value a year. Picking motors
        assumes you know which supplier is at risk.
      </Appear>
    </Scene>
  );
};

export const Outside = () => (
  <Scene
    chapter="How to use it"
    title="5. Or bring your own software"
    note="It gets an ERPNext account and a mailbox, as a real integration would"
  >
    <Appear at={0.6}>
      <Box style={{ fontFamily: "monospace", fontSize: 40, lineHeight: 2.1 }}>
        <div>opslab snapshot restore before-crisis</div>
        <div>opslab cutover purchasing</div>
        <div>
          opslab live --to "2026-10-30 17:00" --run "python3 purchasing.py"
        </div>
      </Box>
    </Appear>
    <Appear at={2.5} style={{ fontSize: 46, marginTop: 60, lineHeight: 1.7 }}>
      Go back to the same day, run it again, compare.
      <br />
      Today: purchasing, production planning and sales order entry.
    </Appear>
  </Scene>
);

export const Limits = () => (
  <Scene title="What it is, and is not">
    {[
      "A laboratory for trying changes to how a company works",
      "Not a model of any real company",
      "Simplified: flat bills of material, one line per product",
      "The shop-floor system covers one line so far",
    ].map((text, i) => (
      <Appear
        key={text}
        at={0.5 + i * 0.8}
        style={{ fontSize: 50, lineHeight: 2.2 }}
      >
        {text}
      </Appear>
    ))}
  </Scene>
);
