import type { Metadata } from "next";
import "@fontsource/sofia-sans-extra-condensed/200.css";
import "@fontsource/sofia-sans-extra-condensed/400.css";
import "@fontsource/barlow/400.css";
import "@fontsource-variable/fraunces";
import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/big-shoulders-display";
import "@fontsource-variable/instrument-sans";
import "./globals.css";

export const metadata: Metadata = {
  title: "Framewise — Find your next movie",
  description:
    "A little less scrolling. A little more cinema. Discover your next favorite film with recommendations inspired by what you love.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" data-fonts="fraunces">
      <body>{children}</body>
    </html>
  );
}
