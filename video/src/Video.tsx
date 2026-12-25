import { Series } from "remotion";
import * as H from "./howto";
import * as S from "./scenes";

export const FPS = 30;

// Seconds each scene stays up.
const scenes: [number, React.ReactNode][] = [
  [5, <S.Title />],
  [8, <S.Company />],
  [10, <S.TwoHalves />],
  [9, <H.Day />],
  [10, <H.Loop />],
  [9, <H.Does />],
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
  [
    12,
    <H.Line
      file="line-overview.mp4"
      title="Line L2 in 3D: gear motors"
      note="A physical simulation in Open Industry Project: belt, sensors, stops, five stations"
    />,
  ],
  [
    16,
    <H.Line
      file="line-stations.mp4"
      title="Unit by unit"
      note="Each machine takes its own time, lights show its state, bad units are pushed off at the end"
    />,
  ],
  [11, <H.Control />],
  [13, <S.Disruption />],
  [12, <S.Experiment />],
  [9, <H.Start />],
  [10, <H.Describe />],
  [11, <H.Compare />],
  [8, <H.Replay />],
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
