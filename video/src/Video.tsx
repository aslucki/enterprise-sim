import { Series } from "remotion";
import * as S from "./scenes";

export const FPS = 30;

// Seconds each scene stays up.
const scenes: [number, React.ReactNode][] = [
  [5, <S.Title />],
  [8, <S.Company />],
  [10, <S.TwoHalves />],
  [8, <S.Systems />],
  [5, <S.Screen file="sales-orders.png" title="Sales orders in ERPNext" />],
  [
    5,
    <S.Screen
      file="purchase-order.png"
      title="A purchase order to a supplier"
    />,
  ],
  [5, <S.Screen file="work-orders.png" title="Work orders for the lines" />],
  [10, <S.Mail />],
  [12, <S.Journey />],
  [13, <S.Disruption />],
  [12, <S.Experiment />],
  [9, <S.Outside />],
  [7, <S.Limits />],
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
