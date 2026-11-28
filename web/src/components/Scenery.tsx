
export const PineMark = ({ size = 26 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className="pine-mark">
    <path d="M16 2 L24 13 H20 L27 22 H19 V29 H13 V22 H5 L12 13 H8 Z" fill="var(--pine)" />
    <circle cx="25" cy="6" r="3" fill="var(--ember)" />
  </svg>
);

export const Ridgeline = ({ className = "" }: { className?: string }) => (
  <svg className={`ridgeline ${className}`} viewBox="0 0 1200 160" preserveAspectRatio="none" aria-hidden>
    <path d="M0 160 L0 95 L90 60 L170 88 L260 35 L350 80 L430 52 L520 92 L610 40 L700 78 L790 30 L880 70 L960 48 L1050 86 L1130 55 L1200 72 L1200 160 Z"
      fill="var(--ridge-far)" />
    <path d="M0 160 L0 120 L70 100 L140 118 L230 82 L320 112 L400 96 L470 120 L560 86 L650 116 L740 98 L820 124 L910 90 L1000 118 L1090 100 L1200 120 L1200 160 Z"
      fill="var(--ridge-near)" />
    {[[120, 112], [138, 116], [585, 98], [604, 104], [930, 100], [948, 106], [966, 110]].map(([x, y], i) => (
      <path key={i} d={`M${x} ${y - 22} L${x + 8} ${y} H${x - 8} Z`} fill="var(--ridge-pines)" />
    ))}
  </svg>
);

export const Campfire = ({ size = 120 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 120 120" aria-hidden className="campfire">
    <ellipse cx="60" cy="104" rx="44" ry="7" fill="var(--ember-glow)" opacity=".35" />
    <g className="flames">
      <path className="flame f1" d="M60 18 C78 42 86 58 76 80 C72 90 48 90 44 80 C34 58 46 44 60 18 Z" fill="var(--ember)" />
      <path className="flame f2" d="M60 44 C70 58 74 68 68 82 C64 88 56 88 52 82 C46 70 52 58 60 44 Z" fill="var(--flame-core)" />
    </g>
    <rect x="22" y="86" width="76" height="11" rx="5.5" transform="rotate(-14 60 92)" fill="var(--log)" />
    <rect x="22" y="86" width="76" height="11" rx="5.5" transform="rotate(14 60 92)" fill="var(--log-dark)" />
  </svg>
);

export const Tent = ({ size = 22 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
    <path d="M12 3 L22 20 H2 Z" fill="currentColor" />
    <path d="M12 9 L15.5 20 H8.5 Z" fill="var(--canvas)" opacity=".85" />
  </svg>
);

export const Flag = ({ size = 18 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
    <path d="M5 3 V22" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    <path d="M6 4 H19 L16 8.5 L19 13 H6 Z" fill="currentColor" />
  </svg>
);
