import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export const C = {
  surface: "#ffffff",
  panel: "#f4f5f7",
  text: "#191919",
  muted: "#666666",
  rule: "#dddddd",
  blue: "#257de0",
  orange: "#f47230",
};

/** Fades and lifts its content in, `at` seconds into the scene. */
export const Appear: React.FC<{
  at?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ at = 0, children, style }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = interpolate(frame, [at * fps, (at + 0.5) * fps], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <div style={{ opacity: p, translate: `0px ${(1 - p) * 24}px`, ...style }}>
      {children}
    </div>
  );
};

export const Scene: React.FC<{
  title: string;
  note?: string;
  chapter?: string;
  children: React.ReactNode;
}> = ({ title, note, chapter, children }) => (
  <AbsoluteFill
    style={{
      background: C.surface,
      color: C.text,
      fontFamily: "system-ui, sans-serif",
      padding: "90px 120px",
      display: "flex",
      flexDirection: "column",
    }}
  >
    {chapter && (
      <div
        style={{
          position: "absolute",
          top: 44,
          left: 120,
          fontSize: 28,
          fontWeight: 700,
          color: C.blue,
        }}
      >
        {chapter}
      </div>
    )}
    <Appear>
      <div style={{ fontSize: 68, fontWeight: 700, lineHeight: 1.15 }}>
        {title}
      </div>
      {note && (
        <div style={{ fontSize: 36, color: C.muted, marginTop: 16 }}>
          {note}
        </div>
      )}
    </Appear>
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
);

export const Box: React.FC<{
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ children, style }) => (
  <div
    style={{
      background: C.panel,
      borderRadius: 24,
      padding: "36px 44px",
      ...style,
    }}
  >
    {children}
  </div>
);
