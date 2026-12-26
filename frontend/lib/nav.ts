export interface NavItem {
  href: string;
  label: string;
  icon: string;
}

export const primaryNav: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: "M3 12l9-9 9 9M5 10v10h5v-6h4v6h5V10" },
  { href: "/learn", label: "Learn", icon: "M4 5a2 2 0 012-2h13v16H6a2 2 0 00-2 2V5zm2 14h13" },
  { href: "/visualize", label: "Visualize", icon: "M4 19V9m6 10V5m6 14v-7m4 7H2" },
  {
    href: "/practice-lab",
    label: "Practice Lab",
    icon: "M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3",
  },
  { href: "/compare", label: "Compare Models", icon: "M8 3v18M16 3v18M3 8h5m8 0h5M3 16h5m8 0h5" },
  {
    href: "/interview",
    label: "Interview Prep",
    icon: "M8 10h8M8 14h5M4 4h16v13H9l-5 4V4z",
  },
  { href: "/tutor", label: "AI Tutor", icon: "M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2 2-5z" },
  { href: "/progress", label: "My Progress", icon: "M4 17l5-5 4 4 7-8M15 8h5v5" },
  {
    href: "/settings",
    label: "Settings",
    icon: "M12 15a3 3 0 100-6 3 3 0 000 6zm7-3l2-1-2-4-2 1a7 7 0 00-2-1l-.5-2h-4L10 7a7 7 0 00-2 1L6 7l-2 4 2 1a7 7 0 000 2l-2 1 2 4 2-1a7 7 0 002 1l.5 2h4l.5-2a7 7 0 002-1l2 1 2-4-2-1a7 7 0 000-2z",
  },
];

export const secondaryNav: NavItem[] = [
  { href: "/account", label: "Account", icon: "M12 12a4 4 0 100-8 4 4 0 000 8zm-8 9a8 8 0 0116 0" },
  { href: "/help", label: "Help", icon: "M9 9a3 3 0 115 2c-1 1-2 1.5-2 3M12 18h.01" },
  { href: "/about", label: "About MLVerse AI", icon: "M12 8h.01M11 12h1v5h1M12 21a9 9 0 100-18 9 9 0 000 18z" },
];
