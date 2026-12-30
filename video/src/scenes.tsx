import {
  Img,
  interpolate,
  OffthreadVideo,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import data from "./data.json";
import mail from "./mail.json";
import { Appear, Box, C, Heading, Scene, SERIF, useProgress } from "./ui";

const { company } = data;
const row: React.CSSProperties = { display: "flex", gap: 30 };
const big: React.CSSProperties = {
  fontFamily: SERIF,
  fontWeight: 600,
  color: C.ink,
};

export const Title = () => (
  <Scene>
    <Appear at={0.2} style={{ ...big, fontSize: 104 }}>
      Enterprise Operations Lab
    </Appear>
    <Appear at={0.9} style={{ fontSize: 46, marginTop: 28 }}>
      An open-source simulator of a manufacturing company
    </Appear>
    <Appear at={1.7} style={{ fontSize: 30, color: C.muted, marginTop: 70 }}>
      The company, its customers, suppliers and figures are invented.
    </Appear>
  </Scene>
);

export const Question = () => (
  <Scene>
    <Appear at={0.2} style={{ fontSize: 46, lineHeight: 1.5 }}>
      A model can read a supplier&apos;s email or check a photograph of a part.
    </Appear>
    <Appear at={1.8} style={{ ...big, fontSize: 80, marginTop: 40 }}>
      What does the company gain from it?
    </Appear>
    <Appear at={3.4} style={{ fontSize: 40, color: C.muted, marginTop: 50 }}>
      A real company can&apos;t run the same year twice. A simulated one can.
    </Appear>
  </Scene>
);

export const Company = () => (
  <Scene
    title={company.name}
    note="Makes actuators and small drives, one plant in Poland"
  >
    <div style={row}>
      {[
        [`${company.people}`, "employees"],
        [`€${Math.round(company.revenue / 1e6)}M`, "planned yearly revenue"],
        [`${company.lines}`, "assembly lines"],
        [`${company.suppliers}`, "suppliers"],
      ].map(([value, label], i) => (
        <Appear key={label} at={0.5 + i * 0.3} style={{ flex: 1 }}>
          <Box>
            <div style={{ ...big, fontSize: 92 }}>{value}</div>
            <div style={{ fontSize: 32, color: C.muted }}>{label}</div>
          </Box>
        </Appear>
      ))}
    </div>
  </Scene>
);

export const Halves = () => {
  const half = (
    title: string,
    note: string,
    items: string[],
    accent?: boolean,
  ) => (
    <Box accent={accent} style={{ flex: 1 }}>
      <Heading>{title}</Heading>
      <div
        style={{
          fontSize: 28,
          color: accent ? C.accent : C.muted,
          margin: "8px 0 24px",
        }}
      >
        {note}
      </div>
      {items.map((item) => (
        <div key={item} style={{ fontSize: 34, lineHeight: 1.75 }}>
          {item}
        </div>
      ))}
    </Box>
  );
  return (
    <Scene title="The world and the company">
      <div style={{ ...row, alignItems: "stretch" }}>
        <Appear at={0.4} style={{ flex: 1, display: "flex" }}>
          {half("The world", "what the company cannot decide", [
            "Customers order and complain",
            "Suppliers deliver late or stop",
            "Machines break down",
            "People are off sick or leave",
          ])}
        </Appear>
        <Appear at={1.4} style={{ flex: 1, display: "flex" }}>
          {half(
            "The company",
            "what you change in an experiment",
            [
              "Sales quotes and enters orders",
              "Planning and purchasing",
              "Production and quality",
              "Warehouse and finance",
            ],
            true,
          )}
        </Appear>
      </div>
    </Scene>
  );
};

const STEPS = [
  ["Order", "orders lost or mistyped"],
  ["Sales", "quotes won or lost"],
  ["Planning", "the forecast is wrong"],
  ["Purchasing", "mail read late"],
  ["Delivery", "late, short, defective"],
  ["Production", "breakdowns, people off"],
  ["Shipping", "not enough in stock"],
  ["Payment", "customers pay late"],
];

// The second row runs right to left, so that the arrows lead through all eight steps.
const PLACES = [0, 1, 2, 3, 7, 6, 5, 4];

const Arrow: React.FC<{
  at: number;
  children: string;
  style: React.CSSProperties;
}> = ({ at, children, style }) => (
  <Appear
    at={at}
    style={{ position: "absolute", fontSize: 44, color: C.muted, ...style }}
  >
    {children}
  </Appear>
);

export const Flow = () => (
  <Scene
    title="From order to payment"
    note="At each step something can go wrong, and it carries through to the next"
  >
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(4, 1fr)",
        gap: "100px 70px",
      }}
    >
      {STEPS.map(([name, wrong], i) => (
        <div
          key={name}
          style={{
            position: "relative",
            gridColumn: (PLACES[i] % 4) + 1,
            gridRow: Math.floor(PLACES[i] / 4) + 1,
          }}
        >
          <Appear at={0.5 + i * 0.6}>
            <Box style={{ height: 130 }}>
              <Heading>{name}</Heading>
            </Box>
          </Appear>
          <Appear
            at={1 + i * 0.6}
            style={{ fontSize: 28, color: C.orange, marginTop: 14 }}
          >
            {wrong}
          </Appear>
          {i < 3 && (
            <Arrow at={0.9 + i * 0.6} style={{ right: -58, top: 36 }}>
              →
            </Arrow>
          )}
          {i === 3 && (
            <Arrow at={0.9 + i * 0.6} style={{ left: "47%", bottom: -80 }}>
              ↓
            </Arrow>
          )}
          {i > 3 && i < 7 && (
            <Arrow at={0.9 + i * 0.6} style={{ left: -58, top: 36 }}>
              ←
            </Arrow>
          )}
        </div>
      ))}
    </div>
  </Scene>
);

export const Screen: React.FC<{
  file: string;
  title: string;
  note: string;
}> = ({ file, title, note }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  return (
    <Scene title={title} note={note}>
      <div
        style={{
          height: 760,
          aspectRatio: "16 / 9",
          alignSelf: "center",
          overflow: "hidden",
          borderRadius: 16,
          border: `2px solid ${C.border}`,
        }}
      >
        <Img
          src={staticFile(file)}
          style={{
            width: "100%",
            scale: interpolate(frame, [0, durationInFrames], [1, 1.12]),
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
    note="Every supplier writes in its own way"
  >
    <Appear at={0.5} style={{ alignSelf: "center", width: 1400 }}>
      <Box>
        <div style={{ fontSize: 28, color: C.muted }}>From: {mail.from}</div>
        <div
          style={{
            fontSize: 32,
            fontWeight: 600,
            color: C.ink,
            margin: "8px 0 18px",
          }}
        >
          {mail.subject}
        </div>
        <div style={{ fontSize: 32, lineHeight: 1.5, whiteSpace: "pre-wrap" }}>
          {mail.body.replace(/\r/g, "")}
        </div>
      </Box>
    </Appear>
    <Appear
      at={3.5}
      style={{
        fontSize: 32,
        color: C.orange,
        textAlign: "center",
        marginTop: 28,
      }}
    >
      Until someone reads it, the company believes the old date.
    </Appear>
  </Scene>
);

export const Line: React.FC<{ file: string; title: string; note: string }> = ({
  file,
  title,
  note,
}) => (
  <Scene title={title} note={note}>
    <div
      style={{
        alignSelf: "center",
        height: 760,
        aspectRatio: "1328 / 796",
        borderRadius: 16,
        overflow: "hidden",
        border: `2px solid ${C.border}`,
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

export const TwoRuns = () => (
  <Scene
    title="Run the same year twice"
    note="Same customers, same causes of trouble, one thing done differently"
  >
    <div style={{ ...row, alignItems: "center", gap: 70 }}>
      <Appear at={0.4} style={{ flex: 1 }}>
        <Box>
          <Heading>Same starting point</Heading>
          <div style={{ fontSize: 30, marginTop: 14 }}>
            company, scenario, random seed
          </div>
        </Box>
      </Appear>
      <div style={{ flex: 1.3 }}>
        <Appear at={1.3}>
          <Box>
            <Heading>Run A: as today</Heading>
          </Box>
        </Appear>
        <Appear at={2} style={{ marginTop: 40 }}>
          <Box accent>
            <Heading>Run B: with your change</Heading>
          </Box>
        </Appear>
      </div>
      <Appear at={3} style={{ flex: 1 }}>
        <Box>
          <Heading>Compare</Heading>
          <div style={{ fontSize: 30, marginTop: 14 }}>
            orders on time, penalties, profit, cash, stock
          </div>
        </Box>
      </Appear>
    </div>
  </Scene>
);

export const Stop = () => {
  const panels: [string, number[]][] = [
    ["Extra hours lines waited for parts", data.stop["lines wait"]],
    [
      "Extra days of lateness on car maker shipments",
      data.stop["OEM orders late"],
    ],
    ["Extra penalties booked at month end", data.stop["penalties booked"]],
  ];
  const drawn = useProgress(0.8, 5);
  const step = 1600 / data.weeks.length;
  const zero = data.weeks.indexOf(0) * step;
  return (
    <Scene
      title="The only motor supplier stops"
      note="What it adds week by week, average of 30 simulated years"
    >
      {panels.map(([title, values]) => {
        const top = Math.max(...values);
        return (
          <div key={title} style={{ marginBottom: 22 }}>
            <div style={{ fontSize: 30, color: C.ink, marginBottom: 8 }}>
              {title}
            </div>
            <svg width={1680} height={150}>
              {values.map((v, i) => {
                const h =
                  i / values.length < drawn ? (Math.max(0, v) / top) * 140 : 0;
                return (
                  <rect
                    key={i}
                    x={i * step + 10}
                    y={148 - h}
                    width={step - 20}
                    height={h}
                    rx={4}
                    fill={C.series1}
                  />
                );
              })}
              <line x1={0} x2={1600} y1={149} y2={149} stroke={C.border} />
              <line
                x1={zero}
                x2={zero}
                y1={0}
                y2={150}
                stroke={C.orange}
                strokeWidth={3}
                strokeDasharray="8 8"
              />
            </svg>
          </div>
        );
      })}
      <div style={{ fontSize: 28, color: C.muted }}>
        Each bar is a week. The dashed line is the day of the stop.
      </div>
    </Scene>
  );
};

export const Checked = () => (
  <Scene
    title="How far it can be trusted"
    note="Expectations were written down before the runs"
  >
    <div style={row}>
      {[
        ["0", "difference between departments' records in 240 simulated years"],
        ["25 / 25", "expected reactions to disturbances went the expected way"],
        [
          "2 of 6",
          "known operations phenomena appear: not enough to study them",
        ],
      ].map(([value, label], i) => (
        <Appear
          key={value}
          at={0.5 + i * 1.1}
          style={{ flex: 1, display: "flex" }}
        >
          <Box style={{ flex: 1 }}>
            <div
              style={{
                ...big,
                fontSize: 90,
                color: i === 2 ? C.orange : C.ink,
              }}
            >
              {value}
            </div>
            <div style={{ fontSize: 32, marginTop: 16, lineHeight: 1.4 }}>
              {label}
            </div>
          </Box>
        </Appear>
      ))}
    </div>
    <Appear at={4.2} style={{ fontSize: 36, marginTop: 60 }}>
      Good for comparing ways of working inside this company. Not a forecast for
      a real one.
    </Appear>
  </Scene>
);

// docs/supplier-mail.md: the motor-crisis scenario, 60 runs.
const MAIL_RESULTS = [
  ["Hours lines wait for parts", "382", "−84"],
  ["Car maker orders on time", "92.7%", "+1.1 pt"],
  ["Late penalties", "€115k", "−€28k"],
  ["Profit after stock holding cost", "€281k", "+€60k"],
];

export const HelpWithMail = () => (
  <Scene
    title="Experiment: AI help with supplier mail"
    note="A small model reads each message; the buyer still decides. A year with a supplier in trouble."
  >
    <div style={{ display: "flex", fontSize: 30, color: C.muted }}>
      <div style={{ flex: 2 }} />
      <div style={{ flex: 1, textAlign: "right" }}>Without help</div>
      <div style={{ flex: 1, textAlign: "right" }}>Change with help</div>
    </div>
    {MAIL_RESULTS.map(([name, before, change], i) => (
      <Appear
        key={name}
        at={0.6 + i * 0.7}
        style={{
          display: "flex",
          fontSize: 44,
          padding: "22px 0",
          borderBottom: `2px solid ${C.border}`,
        }}
      >
        <div style={{ flex: 2 }}>{name}</div>
        <div style={{ flex: 1, textAlign: "right" }}>{before}</div>
        <div style={{ flex: 1, textAlign: "right", color: C.accent }}>
          {change}
        </div>
      </Appear>
    ))}
    <Appear at={4.5} style={{ fontSize: 34, color: C.orange, marginTop: 40 }}>
      In a normal year it changes nothing measurable. If it misses 3% of
      messages, the gain is gone.
    </Appear>
  </Scene>
);

export const Stations = () => {
  const X = (v: number) => 560 + ((v + 0.02) / 0.12) * 1080;
  const shown = useProgress(0.6, 3);
  return (
    <Scene
      title="Experiment: which station to improve"
      note="Change in line output: simulation against a calculation on paper"
    >
      <div style={{ display: "flex", gap: 50, fontSize: 28, marginBottom: 10 }}>
        <span>
          <span style={{ color: C.series1 }}>● </span>simulation, 95% interval
        </span>
        <span>
          <span style={{ color: C.series2 }}>◇ </span>calculation on paper
        </span>
      </div>
      <svg width={1680} height={720} style={{ fontSize: 28, fill: C.body }}>
        {[0, 0.02, 0.04, 0.06, 0.08, 0.1].map((v) => (
          <g key={v}>
            <line x1={X(v)} x2={X(v)} y1={0} y2={670} stroke={C.border} />
            <text x={X(v)} y={710} textAnchor="middle" fill={C.muted}>
              {v ? `+${Math.round(v * 100)}%` : "0"}
            </text>
          </g>
        ))}
        {data.stations.map((s, i) => {
          const group = Math.floor(i / 5);
          const y = 62 + i * 58 + group * 58;
          const px = X(s.paper);
          return (
            <g key={i} opacity={i / data.stations.length < shown ? 1 : 0}>
              {i % 5 === 0 && (
                <text x={0} y={y - 40} fill={C.ink} fontWeight={600}>
                  {group ? "Half as many jams" : "10% faster"}
                </text>
              )}
              <text x={30} y={y + 10}>
                {s.name}
              </text>
              <line
                x1={X(s.low)}
                x2={X(s.high)}
                y1={y}
                y2={y}
                stroke={C.series1}
                strokeWidth={4}
              />
              <circle cx={X(s.gain)} cy={y} r={11} fill={C.series1} />
              <path
                d={`M${px} ${y - 14} l14 14 -14 14 -14 -14 z`}
                fill="none"
                stroke={C.series2}
                strokeWidth={4}
              />
            </g>
          );
        })}
      </svg>
    </Scene>
  );
};

export const TryIt = () => (
  <Scene title="Try it" note="These commands need only uv: no Docker, no ERP">
    <Box style={{ fontFamily: "monospace", fontSize: 38, lineHeight: 2.2 }}>
      {[
        "git clone https://github.com/aslucki/enterprise-sim",
        "cd enterprise-sim",
        "uv run opslab summary",
        "uv run opslab simulate --no-erp --scenario motor-crisis",
        "uv run opslab compare baseline motor-crisis",
      ].map((line, i) => (
        <Appear key={line} at={0.5 + i * 0.6}>
          <span style={{ color: C.muted }}>$ </span>
          {line}
        </Appear>
      ))}
    </Box>
  </Scene>
);

export const End = () => (
  <Scene>
    <Appear at={0.2} style={{ ...big, fontSize: 80 }}>
      github.com/aslucki/enterprise-sim
    </Appear>
    <Appear at={1} style={{ fontSize: 40, marginTop: 30 }}>
      MIT licence: use it, change it, build on it.
    </Appear>
    <Appear at={1.8} style={{ fontSize: 34, color: C.muted, marginTop: 60 }}>
      slucki.com
    </Appear>
  </Scene>
);
