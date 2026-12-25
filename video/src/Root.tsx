import { Composition } from "remotion";
import { duration, FPS, Video } from "./Video";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Explainer"
    component={Video}
    durationInFrames={duration}
    fps={FPS}
    width={1920}
    height={1080}
  />
);
