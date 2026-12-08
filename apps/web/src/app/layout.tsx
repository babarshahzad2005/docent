import type { Metadata, Viewport } from "next";
import { Inter, Newsreader } from "next/font/google";

import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const newsreader = Newsreader({
  subsets: ["latin"],
  variable: "--font-newsreader",
  axes: ["opsz"],
});

export const metadata: Metadata = {
  title: "Docent",
  description: "Ask questions of your documents and get answers with verified citations.",
};

// The phone's status bar and browser chrome take the page's colour (DESIGN.md: --bg), and the
// on-screen keyboard shrinks the layout so the ask box stays above it.
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  interactiveWidget: "resizes-content",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3f2ee" },
    { media: "(prefers-color-scheme: dark)", color: "#1a1a18" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} ${newsreader.variable}`}>
      <body>{children}</body>
    </html>
  );
}
