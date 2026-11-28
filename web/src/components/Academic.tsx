export const BrandMark = ({ size = 26 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className="brand-mark">
    <path d="M16 5 L30 11.5 L16 18 L2 11.5 Z" fill="var(--primary)" />
    <path d="M8 15.5 V21.5 C8 24 12 26 16 26 C20 26 24 24 24 21.5 V15.5 L16 19.2 Z" fill="var(--primary)" opacity=".8" />
    <path d="M28 12.5 V20" stroke="var(--secondary)" strokeWidth="1.8" strokeLinecap="round" />
  </svg>
);

export const HeroArt = ({ size = 120 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 120 120" aria-hidden className="hero-art">
    <rect x="18" y="82" width="84" height="14" rx="2" fill="currentColor" opacity=".9" />
    <rect x="26" y="66" width="72" height="14" rx="2" fill="currentColor" opacity=".7" />
    <rect x="14" y="50" width="78" height="14" rx="2" fill="currentColor" opacity=".5" />
    <path d="M60 14 L100 32 L60 50 L20 32 Z" fill="var(--gold)" />
    <path d="M100 34 V48" stroke="var(--gold)" strokeWidth="3" strokeLinecap="round" />
  </svg>
);

export const BookIcon = ({ size = 20 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
    <path d="M3 5 C7 4 10 4.5 12 6 C14 4.5 17 4 21 5 V19 C17 18 14 18.5 12 20 C10 18.5 7 18 3 19 Z" fill="currentColor" />
    <path d="M12 6 V20" stroke="var(--canvas)" strokeWidth="1.4" />
  </svg>
);

export const CapIcon = ({ size = 18 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
    <path d="M12 4 L23 9 L12 14 L1 9 Z" fill="currentColor" />
    <path d="M6 12 V16.5 C6 18 9 19.5 12 19.5 C15 19.5 18 18 18 16.5 V12 L12 14.8 Z" fill="currentColor" opacity=".8" />
  </svg>
);
