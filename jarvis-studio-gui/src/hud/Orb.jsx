/* Orb.jsx — JARVIS's presence on the home screen.
   A minimal, head-only character: a diffused aurora sphere (cyan / violet / soft
   blue, foggy edges) floating gently on a clean off-white stage. The face is drawn
   with clean glowing white vector lines — high curved eyebrows, dot eyes and a
   prominent L-shaped nose — and the mouth opens/closes while JARVIS is speaking.
   Pure CSS + SVG animation (transform/opacity only), so it costs no JS per frame. */

export default function Orb({ status = "idle", label, onClick }) {
  return (
    <button type="button" className={`orb orb--${status}`} onClick={onClick}
            aria-label={label} title={label}>
      <span className="orb-stage" aria-hidden="true">
        <span className="orb-aura orb-aura--a" />
        <span className="orb-aura orb-aura--b" />
        <span className="orb-aura orb-aura--c" />
        <span className="orb-aura orb-aura--d" />
        <span className="orb-aura orb-aura--veil" />
        <svg className="orb-face" viewBox="0 0 240 240" role="presentation">
          <defs>
            <filter id="orb-line-glow" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="1.4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          <g className="orb-features" filter="url(#orb-line-glow)">
            {/* high, gently curved Notion-style eyebrows */}
            <path className="orb-brow orb-brow--l" d="M82 97 Q97 80 113 91" />
            <path className="orb-brow orb-brow--r" d="M127 91 Q143 80 158 97" />
            {/* simple dot eyes */}
            <circle className="orb-eye" cx="100" cy="112" r="3.8" />
            <circle className="orb-eye" cx="140" cy="112" r="3.8" />
            {/* prominent L-shaped nose line */}
            <path className="orb-nose" d="M120 104 V135 L131 140" />
            {/* calm closed mouth (idle) */}
            <path className="orb-mouth-line" d="M109 154 Q120 159 131 154" />
            {/* open mouth (speaking) */}
            <ellipse className="orb-mouth-open" cx="120" cy="155" rx="10.5" ry="5.5" />
          </g>
        </svg>
      </span>
      <span className="orb-ripple" aria-hidden="true" />
      <span className="orb-ripple orb-ripple--2" aria-hidden="true" />
      <span className="orb-arc" aria-hidden="true" />
    </button>
  );
}
