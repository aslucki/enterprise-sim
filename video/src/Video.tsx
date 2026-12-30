import { Series } from "remotion";
import * as S from "./scenes";

export const FPS = 30;

// Seconds each scene stays up.
const scenes: [number, React.ReactNode][] = [
  [5, <S.Title />],
  [7, <S.Question />],
  [6, <S.Company />],
  [8, <S.Halves />],
  [9, <S.Flow />],
  [
    5,
    <S.Screen
      file="purchase-order.png"
      title="It runs on real software"
      note="A purchase order the simulated company created in ERPNext"
    />,
  ],
  [
    4,
    <S.Screen
      file="work-orders.png"
      title="It runs on real software"
      note="Work orders for the four lines"
    />,
  ],
  [8, <S.Mail />],
  [
    9,
    <S.Line
      file="line-overview.mp4"
      title="One line is also simulated in 3D"
      note="Open Industry Project, a control program in Structured Text, signals over OPC UA"
    />,
  ],
  [
    11,
    <S.Line
      file="line-stations.mp4"
      title="Unit by unit"
      note="Each station takes its own time and now and then jams; bad units are pushed off"
    />,
  ],
  [7, <S.TwoRuns />],
  [10, <S.Stop />],
  [9, <S.Checked />],
  [10, <S.HelpWithMail />],
  [10, <S.Stations />],
  [7, <S.TryIt />],
  [5, <S.End />],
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
