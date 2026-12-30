import "@fontsource-variable/inter";
import "@fontsource-variable/source-serif-4";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

// The colours of slucki.com.
export const C = {
  bg: "#0c0d0f",
  panel: "#131518",
  border: "#2b2f36",
  ink: "#ededef",
  body: "#c9cbd0",
  muted: "#8e939c",
  accent: "#93b9f5",
  orange: "#e8a54b",
  series1: "#338ced",
  series2: "#e76624",
};
export const SANS = "'Inter Variable', system-ui, sans-serif";
export const SERIF = "'Source Serif 4 Variable', Georgia, serif";

const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
} as const;

/** How far something has got, from 0 to 1, starting `at` seconds into the scene. */
export const useProgress = (at: number, seconds = 0.5) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return interpolate(frame, [at * fps, (at + seconds) * fps], [0, 1], clamp);
};

/** Fades and lifts its content in, `at` seconds into the scene. */
export const Appear: React.FC<{
  at?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ at = 0, children, style }) => {
  const p = useProgress(at);
  return (
    <div style={{ opacity: p, translate: `0px ${(1 - p) * 20}px`, ...style }}>
      {children}
    </div>
  );
};

export const Scene: React.FC<{
  title?: string;
  note?: string;
  children: React.ReactNode;
}> = ({ title, note, children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const leaving = interpolate(
    frame,
    [durationInFrames - fps / 3, durationInFrames - 1],
    [1, 0],
    clamp,
  );
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      <AbsoluteFill
        style={{
          opacity: leaving,
          color: C.body,
          fontFamily: SANS,
          padding: "80px 120px",
          display: "flex",
          flexDirection: "column",
        }}
      >
        {title && (
          <Appear>
            <div
              style={{
                fontFamily: SERIF,
                fontSize: 64,
                fontWeight: 600,
                color: C.ink,
              }}
            >
              {title}
            </div>
            {note && (
              <div style={{ fontSize: 34, color: C.muted, marginTop: 10 }}>
                {note}
              </div>
            )}
          </Appear>
        )}
        <div
          style={{
            flex: 1,
            minHeight: 0,
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
          }}
        >
          {children}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const Box: React.FC<{
  children: React.ReactNode;
  accent?: boolean;
  style?: React.CSSProperties;
}> = ({ children, accent, style }) => (
  <div
    style={{
      background: C.panel,
      border: `2px solid ${accent ? C.accent : C.border}`,
      borderRadius: 18,
      padding: "28px 34px",
      ...style,
    }}
  >
    {children}
  </div>
);

export const Heading: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => (
  <div style={{ fontSize: 40, fontWeight: 600, color: C.ink }}>{children}</div>
);
