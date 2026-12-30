import { Series } from "remotion";
import * as S from "./scenes";

export const FPS = 30;

// Seconds each scene stays up.
const scenes: [number, React.ReactNode][] = [
  [5, <S.Title />],
  [9, <S.Halves />],
  [18, <S.Day />],
  [
    5,
    <S.Screen
      file="sales-orders.png"
      title="The records are in a real ERP system"
      note="ERPNext: customer orders"
    />,
  ],
  [
    4,
    <S.Screen
      file="work-orders.png"
      title="The records are in a real ERP system"
      note="ERPNext: work orders for the lines"
    />,
  ],
  [
    4,
    <S.Screen
      file="purchase-order.png"
      title="The records are in a real ERP system"
      note="ERPNext: a purchase order to a supplier"
    />,
  ],
  [8, <S.Mail />],
  [11, <S.Journey />],
  [
    9,
    <S.Line
      file="line-overview.mp4"
      title="One of the lines also runs in 3D"
      note="Gear motors pass five stations, controlled by a PLC program"
    />,
  ],
  [
    12,
    <S.Line
      file="line-stations.mp4"
      title="Unit by unit"
      note="Each station takes its own time and now and then jams; rejected units are pushed off"
    />,
  ],
  [10, <S.MotorStock />],
  [13, <S.MotorStock compare />],
  [8, <S.OwnProgram />],
  [6, <S.End />],
];

export const duration = scenes.reduce(
  (sum, [seconds]) => sum + seconds * FPS,
  0,
);

export const Video = () => (
  <Series>
    {scenes.map(([seconds, scene], i) => (
      <Series.Sequence key={i} durationInFrames={seconds * FPS}>
        {scene}
      </Series.Sequence>
    ))}
  </Series>
);
