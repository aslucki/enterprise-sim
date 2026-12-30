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
      {company.name}: {company.people} people, {company.lines} assembly lines.
      The company and all its figures are invented.
    </Appear>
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
    <Scene
      title="What is inside"
      note="It plays out a year of the company, event by event, with chance in it"
    >
      <div style={{ ...row, alignItems: "stretch" }}>
        <Appear at={0.4} style={{ flex: 1, display: "flex" }}>
          {half("The world", "what happens to the company", [
            "Customers order and complain",
            "Suppliers deliver late or stop",
            "Machines break down",
            "People are off sick or leave",
          ])}
        </Appear>
        <Appear at={1.4} style={{ flex: 1, display: "flex" }}>
          {half(
            "The company",
            "what it does about it",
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
    title="Suppliers write in their own words"
    note="A later delivery date, somewhere in an email"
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

const day = (iso: string) =>
  new Date(iso.slice(0, 10)).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });

export const Day = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const rows = data.day as [string, string, string, boolean][];
  const [each, visible, height] = [0.85, 9, 76];
  // The list moves up as new events arrive, like a log being written.
  const scrolled = Math.max(0, frame / fps / each - visible + 1);
  return (
    <Scene
      title="One day inside it: 19 October"
      note="A selection from the event log. In orange: things going wrong."
    >
      <div style={{ height: visible * height, overflow: "hidden" }}>
        <div
          style={{
            translate: `0px ${-Math.min(scrolled, rows.length - visible) * height}px`,
          }}
        >
          {rows.map(([time, who, what, bad], i) => (
            <Appear
              key={time + what}
              at={0.3 + i * each}
              style={{
                display: "flex",
                alignItems: "center",
                height,
                fontSize: 36,
                borderBottom: `2px solid ${C.border}`,
              }}
            >
              <div
                style={{
                  width: 170,
                  color: C.muted,
                  fontVariantNumeric: "tabular-nums",
                }}
              >
                {time}
              </div>
              <div style={{ width: 330, color: C.accent }}>{who}</div>
              <div style={{ color: bad ? C.orange : C.body }}>{what}</div>
            </Appear>
          ))}
        </div>
      </div>
    </Scene>
  );
};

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
      "Parts are ordered and arrive",
    ],
    [
      `from ${day(first("production started").time)}`,
      "Production starts, on the car maker's forecast",
    ],
    [
      at(first("sales order received").time),
      "The customer's order arrives by mail",
    ],
    [at(first("sales order entered").time), "Sales enters it"],
    [at(last("production finished").time), "The last batch is finished"],
    [at(first("goods shipped").time), "The warehouse ships it"],
    [at(first("sales invoice issued").time), "Finance invoices it"],
  ];
  return (
    <Scene
      title="Every order can be traced"
      note={`One of them, among ${data.events.toLocaleString("en-GB")} events in the simulated year`}
    >
      {list.map(([when, what], i) => (
        <Appear
          key={what}
          at={0.5 + i * 1.1}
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
              fontSize: 36,
              color: C.muted,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            {when}
          </div>
          <div
            style={{
              width: 24,
              height: 24,
              borderRadius: 12,
              background: C.series1,
            }}
          />
          <div style={{ fontSize: 44 }}>{what}</div>
        </Appear>
      ))}
    </Scene>
  );
};

/** The stock of micro motors through the year; with `compare`, also the same year with more motors held. */
export const MotorStock: React.FC<{ compare?: boolean }> = ({ compare }) => {
  const [W, H, L, B] = [1680, compare ? 440 : 620, 130, 60];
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
  const drawn = useProgress(0.6, 6) * W;
  const path = (series: (string | number)[][]) =>
    series
      .map(([d, v], i) => `${i ? "L" : "M"}${x(d as string)},${y(v as number)}`)
      .join(" ");
  const [today, held] = data.rerun;
  const table: [string, string, string][] = [
    [
      "Car maker orders on time",
      `${(today.on_time_oem * 100).toFixed(0)}%`,
      `${(held.on_time_oem * 100).toFixed(0)}%`,
    ],
    [
      "Hours lines wait for parts",
      today.waiting_hours.toFixed(0),
      held.waiting_hours.toFixed(0),
    ],
    [
      "Money tied up in stock",
      `€${(today.stock / 1e6).toFixed(1)}M`,
      `€${(held.stock / 1e6).toFixed(1)}M`,
    ],
  ];
  return (
    <Scene
      title={
        compare
          ? "Then run the same year again, differently"
          : "Something goes wrong: the motor supplier stops"
      }
      note={
        compare
          ? "Same orders, same breakdowns. The only change: six weeks of motors in stock instead of two."
          : "Micro motors in stock through 2026, one simulated run"
      }
    >
      {compare && (
        <div
          style={{ display: "flex", gap: 50, fontSize: 28, marginBottom: 10 }}
        >
          <span>
            <b style={{ color: C.series1 }}>━ </b>two weeks of stock
          </span>
          <span>
            <b style={{ color: C.series2 }}>━ </b>six weeks of motors
          </span>
        </div>
      )}
      <svg width={W} height={H} style={{ fontSize: 28, fill: C.muted }}>
        <rect
          x={x(data.outage[0])}
          y={10}
          width={x(data.outage[1]) - x(data.outage[0])}
          height={H - B}
          fill={C.panel}
        />
        <text x={x(data.outage[0]) + 14} y={46} fill={C.orange}>
          Supplier not delivering
        </text>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line
              x1={L}
              x2={W - 20}
              y1={y(top * f)}
              y2={y(top * f)}
              stroke={C.border}
            />
            <text x={L - 16} y={y(top * f) + 10} textAnchor="end">
              {(top * f) / 1000}k
            </text>
          </g>
        ))}
        {["Jan", "Mar", "May", "Jul", "Sep", "Nov"].map((m, i) => (
          <text
            key={m}
            x={x(`2026-${String(i * 2 + 1).padStart(2, "0")}-04`)}
            y={H - 8}
          >
            {m}
          </text>
        ))}
        <clipPath id="reveal">
          <rect x={0} y={0} width={drawn} height={H} />
        </clipPath>
        <g
          clipPath="url(#reveal)"
          fill="none"
          strokeWidth={5}
          strokeLinejoin="round"
        >
          <path d={path(data.stock)} stroke={C.series1} />
          {compare && <path d={path(data.buffered)} stroke={C.series2} />}
        </g>
      </svg>
      {compare && (
        <Appear at={5} style={{ marginTop: 24, fontSize: 32 }}>
          {table.map(([name, a, b]) => (
            <div
              key={name}
              style={{
                display: "flex",
                padding: "8px 0",
                borderBottom: `2px solid ${C.border}`,
              }}
            >
              <div style={{ width: 760 }}>{name}</div>
              <div style={{ width: 260, textAlign: "right", color: C.series1 }}>
                {a}
              </div>
              <div style={{ width: 260, textAlign: "right", color: C.series2 }}>
                {b}
              </div>
            </div>
          ))}
          <div style={{ fontSize: 26, color: C.muted, marginTop: 12 }}>
            Averages of 20 simulated years.
          </div>
        </Appear>
      )}
    </Scene>
  );
};

export const OwnProgram = () => (
  <Scene
    title="Or connect your own program"
    note="It works through the ERP system and a mailbox, as it would in a real company"
  >
    <div style={{ ...row, alignItems: "center", gap: 70 }}>
      <Appear at={0.4} style={{ flex: 1 }}>
        <Box accent>
          <Heading>Your program</Heading>
          <div style={{ fontSize: 30, marginTop: 14 }}>
            buys parts, plans production or enters orders
          </div>
        </Box>
      </Appear>
      <div style={{ fontSize: 70, color: C.muted }}>⇄</div>
      <Appear at={1.4} style={{ flex: 0.8 }}>
        <Box>
          <Heading>ERPNext</Heading>
        </Box>
        <Box style={{ marginTop: 40 }}>
          <Heading>Mailbox</Heading>
        </Box>
      </Appear>
      <div style={{ fontSize: 70, color: C.muted }}>⇄</div>
      <Appear at={2.4} style={{ flex: 1 }}>
        <Box>
          <Heading>The company</Heading>
          <div style={{ fontSize: 30, marginTop: 14 }}>
            suppliers, customers and lines carry on
          </div>
        </Box>
      </Appear>
    </div>
  </Scene>
);

export const End = () => (
  <Scene>
    <Appear at={0.2} style={{ ...big, fontSize: 72 }}>
      The simulator is on GitHub, free to use.
    </Appear>
    <Appear at={1} style={{ fontSize: 48, color: C.accent, marginTop: 40 }}>
      github.com/aslucki/enterprise-sim
    </Appear>
    <Appear at={1.8} style={{ fontSize: 32, color: C.muted, marginTop: 60 }}>
      MIT licence
    </Appear>
  </Scene>
);
