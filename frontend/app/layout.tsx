import type { Metadata, Viewport } from "next";
import { Sora } from "next/font/google";
import "./globals.css";
import NeuralBackground from "@/components/NeuralBackground";
import AiCoreBackground from "@/components/AiCoreBackground";

const brandFont = Sora({ subsets: ["latin"], variable: "--font-sora", display: "swap" });

export const metadata: Metadata = {
  title: { default: "MLVerse AI", template: "%s | MLVerse AI" },
  description:
    "Learn, visualize, experiment with and build machine learning models. Your universe of artificial intelligence.",
};

export const viewport: Viewport = {
  themeColor: "#0b1020",
  colorScheme: "dark",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`h-full antialiased ${brandFont.variable}`}>
      <body className="min-h-full">
        <NeuralBackground />
        <AiCoreBackground />
        <div style={{ position: "relative", zIndex: 10 }}>{children}</div>
      </body>
    </html>
  );
}
