// LedgerCore motion presets — Motion for React (npm i motion)
import type { Transition, Variants } from "motion/react";

type Bezier = [number, number, number, number];
export const ease: { out: Bezier; in: Bezier; inOut: Bezier } = {
  out: [0.22, 1, 0.36, 1],
  in: [0.55, 0, 1, 0.45],
  inOut: [0.65, 0, 0.35, 1],
};

export const dur = { instant: 0.09, fast: 0.16, base: 0.24, slow: 0.42, hero: 0.64 } as const;

export const spring = {
  snappy: { type: "spring", stiffness: 420, damping: 32 } as Transition, // tabs, toggles, layoutId pills
  soft: { type: "spring", stiffness: 260, damping: 24 } as Transition,   // dialogs, sheets, success, account reveal
};

export const page: Variants = {
  hidden: { opacity: 0, y: 8 },
  show: { opacity: 1, y: 0, transition: { duration: dur.base, ease: ease.out, staggerChildren: 0.04 } },
};
export const item: Variants = {
  hidden: { opacity: 0, y: 8 },
  show: { opacity: 1, y: 0, transition: { duration: dur.base, ease: ease.out } },
};

/** Auth: brand panel x and form swap */
export const authPanel = (mode: "in" | "up") => ({ x: mode === "in" ? "100%" : "0%", transition: { duration: dur.hero, ease: ease.inOut } });
export const authForm = (dir: 1 | -1): Variants => ({
  hidden: { opacity: 0, x: 24 * dir },
  show: { opacity: 1, x: 0, transition: { delay: 0.18, duration: 0.32, ease: ease.out } },
  exit: { opacity: 0, x: -24 * dir, transition: { duration: 0.2, ease: ease.in } },
});

/** Success moment choreography (start only after the procedure returns) */
export const success = {
  sheet: { initial: { opacity: 0, y: 24, scale: 0.96 }, animate: { opacity: 1, y: 0, scale: 1, transition: spring.soft } },
  halo: { initial: { opacity: 0, scale: 0.6 }, animate: { opacity: 1, scale: 1, transition: { delay: 0.12, ...spring.soft } } },
  check: { initial: { pathLength: 0 }, animate: { pathLength: 1, transition: { delay: 0.16, duration: 0.42, ease: ease.out } } },
  slip: { initial: { height: 0, opacity: 0 }, animate: { height: "auto", opacity: 1, transition: { delay: 0.38, duration: 0.42, ease: ease.out } } },
};

/** Account reveal */
export const accountReveal = {
  initial: { opacity: 0, rotateX: 60, y: 40, transformPerspective: 1000 },
  animate: { opacity: 1, rotateX: 0, y: 0, transition: spring.soft },
};
