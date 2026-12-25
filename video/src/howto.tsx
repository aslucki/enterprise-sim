import { OffthreadVideo, staticFile } from "remotion";
import data from "./data.json";
import { Appear, Box, C, Scene } from "./ui";

const HOW = "How it works";
const FACTORY = "The factory";
const USE = "How to use it";

export const Day = () => {
  const day = [
    ["05:00", "Planning releases work orders for the lines"],
    ["06:00", "Mondays: who is at work this week"],
    ["08:00", "Purchasing looks for parts about to run out"],
    ["09:00", "Sales reads customers' mail; Mondays, parts are ordered"],
    ["10:00", "The warehouse ships; quality reads complaints"],
    ["12:00", "Suppliers read what the company sent them"],
    ["14:00", "Sales reads mail again, then a second shipment round"],
  ];
  return (
    <Scene
      chapter={HOW}
      title="Time moves event by event"
      note="The lines run by the second; offices work at set hours"
    >
      {day.map(([time, what], i) => (
        <Appear
          key={time}
          at={0.4 + i * 0.7}
          style={{ display: "flex", gap: 50, fontSize: 42, lineHeight: 1.9 }}
        >
          <div
            style={{
              width: 140,
              color: C.blue,
              fontWeight: 700,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            {time}
          </div>
          <div>{what}</div>
        </Appear>
      ))}
    </Scene>
  );
};

export const Loop = () => {
  const steps = [
    ["Something happens", "an order, a late truck, a breakdown"],
    ["It is recorded", "an ERPNext document, an e-mail"],
    ["The company reads", "only what was recorded"],
    ["Someone decides", "late or wrong at times, as people are"],
  ];
  return (
    <Scene
      chapter={HOW}
      title="The company lives on its records"
      note="Its mistakes have consequences in the world"
    >
      <div style={{ display: "flex", alignItems: "stretch", gap: 16 }}>
        {steps.map(([name, what], i) => (
          <Appear
            key={name}
            at={0.5 + i}
            style={{ display: "flex", flex: 1, alignItems: "center", gap: 16 }}
          >
            <Box style={{ flex: 1, height: 260, padding: "36px 28px" }}>
              <div style={{ fontSize: 44, fontWeight: 700 }}>{name}</div>
              <div style={{ fontSize: 32, color: C.muted, marginTop: 20 }}>
                {what}
              </div>
            </Box>
            {i < steps.length - 1 && (
              <div style={{ fontSize: 48, color: C.muted }}>→</div>
            )}
          </Appear>
        ))}
      </div>
      <Appear at={5} style={{ fontSize: 44, marginTop: 80, lineHeight: 1.7 }}>
        A date nobody updates stays wrong. An order typed wrong is shipped
        wrong.
        <br />
        The same random seed gives the same year, so two ways of working can be
        compared.
      </Appear>
    </Scene>
  );
};

export const Does = () => {
  const list = (title: string, items: string[], at: number) => (
    <Appear at={at} style={{ flex: 1, display: "flex" }}>
      <Box style={{ flex: 1 }}>
        <div style={{ fontSize: 48, fontWeight: 700, marginBottom: 20 }}>
          {title}
        </div>
        {items.map((item) => (
          <div key={item} style={{ fontSize: 36, lineHeight: 1.75 }}>
            {item}
          </div>
        ))}
      </Box>
    </Appear>
  );
  return (
    <Scene chapter={HOW} title="What it does">
      <div style={{ display: "flex", gap: 40 }}>
        {list(
          "The business",
          [
            "Quotes and orders",
            "Forecast and planning",
            "Purchasing and receiving",
            "Production and quality",
            "Shipping and invoicing",
            "Payroll, tax and cash",
          ],
          0.4,
        )}
        {list(
          "What goes wrong",
          [
            "Suppliers late or short",
            "A supplier stops",
            "Breakdowns and jams",
            "Sickness and leavers",
            "Defective parts",
            "Mail left unread",
          ],
          1.4,
        )}
        {list(
          "What is measured",
          [
            "On-time delivery",
            "Profit and cash",
            "Stock held",
            "Hours lines wait",
            "Scrap and complaints",
            "Penalties",
          ],
          2.4,
        )}
      </div>
    </Scene>
  );
};

export const Line: React.FC<{ file: string; title: string; note: string }> = ({
  file,
  title,
  note,
}) => (
  <Scene chapter={FACTORY} title={title} note={note}>
    <div
      style={{
        alignSelf: "center",
        height: 720,
        aspectRatio: "1328 / 796",
        borderRadius: 16,
        overflow: "hidden",
      }}
    >
      <OffthreadVideo
        src={staticFile(file)}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
        muted
      />
    </div>
  </Scene>
);

export const Control = () => (
  <Scene
    chapter={FACTORY}
    title="A control program runs the line"
    note="Structured Text, as on a real PLC; signals are published over OPC UA"
  >
    <div style={{ display: "flex", gap: 20 }}>
      {data.stations.map((s, i) => (
        <Appear
          key={s.name}
          at={0.4 + i * 0.4}
          style={{ flex: 1, display: "flex" }}
        >
          <Box style={{ flex: 1, padding: "30px 24px" }}>
            <div style={{ fontSize: 34, fontWeight: 700, height: 100 }}>
              {s.name}
            </div>
            <div style={{ fontSize: 72, fontWeight: 800 }}>{s.seconds} s</div>
            <div style={{ fontSize: 28, color: C.muted }}>
              jams on {(s.jam * 100).toFixed(1)}% of units
            </div>
          </Box>
        </Appear>
      ))}
    </div>
    <Appear at={3} style={{ fontSize: 40, marginTop: 70, lineHeight: 1.8 }}>
      A stop holds each unit; the machine works; the unit moves on when the next
      station is free.
      <br />A day run without graphics: {Math.round(data.performance * 100)}% of
      ideal output, used by the yearly simulation.
    </Appear>
  </Scene>
);

const Terminal: React.FC<{ lines: string[]; size?: number }> = ({
  lines,
  size = 38,
}) => (
  <div
    style={{
      background: "#191919",
      color: "#efefef",
      borderRadius: 24,
      padding: "40px 48px",
      fontFamily: "monospace",
      fontSize: size,
      lineHeight: 1.75,
      whiteSpace: "pre-wrap",
    }}
  >
    {lines.map((line, i) => (
      <Appear key={i} at={0.4 + i * 0.25}>
        <span style={{ color: line.startsWith("#") ? "#9c9c9c" : undefined }}>
          {line || " "}
        </span>
      </Appear>
    ))}
  </div>
);

export const Start = () => (
  <Scene
    chapter={USE}
    title="1. Start the company"
    note="Needs uv and Docker; about 20 minutes the first time"
  >
    <Terminal
      size={32}
      lines={[
        "uv run opslab up",
        "",
        "# then open:",
        "# ERPNext    http://localhost:8080",
        "# OpenMES    http://localhost:8081",
        "# Historian  http://localhost:3000",
        "# SCADA      http://localhost:1881",
        "",
        "# the 3D line, separately (needs Open Industry Project):",
        "uv run opslab line",
      ]}
    />
  </Scene>
);

export const Describe = () => (
  <Scene
    chapter={USE}
    title="2. Say what happens"
    note="The company is described in enterprise/*.yaml, each what-if in a scenario file"
  >
    <Terminal
      lines={["# scenarios/motor-crisis.yaml", ...data.scenario.split("\n")]}
      size={34}
    />
    <Appear at={3} style={{ fontSize: 40, marginTop: 50 }}>
      Change demand, suppliers, breakdowns, staff, or the rules the company
      follows.
    </Appear>
  </Scene>
);

export const Compare = () => (
  <Scene
    chapter={USE}
    title="3. Compare"
    note="Without ERPNext a year takes seconds, so ideas can be tried quickly"
  >
    <Terminal
      lines={["$ uv run opslab compare baseline motor-crisis", ...data.compare]}
      size={34}
    />
  </Scene>
);

export const Replay = () => (
  <Scene
    chapter={USE}
    title="4. Look closely at any day"
    note="Save the company, let it live on, follow one order, go back"
  >
    <Terminal
      lines={[
        "uv run opslab snapshot restore before-crisis",
        'uv run opslab advance --to "2026-09-25 08:00"',
        "uv run opslab trace            # one order, quotation to payment",
        "uv run opslab snapshot restore before-crisis",
      ]}
    />
  </Scene>
);
