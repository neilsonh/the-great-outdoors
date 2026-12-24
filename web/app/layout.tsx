import type { Metadata, Viewport } from "next";
import { Geist, National_Park } from "next/font/google";
import { preconnect } from "react-dom";
import "./globals.css";

const geist = Geist({ subsets: ["latin"], variable: "--font-geist-sans" });

const park = National_Park({ subsets: ["latin"], variable: "--font-national-park" });

export const metadata: Metadata = {
  title: "The Great Outdoors",
  description: "Campgrounds, trails, climbing, skiing and hot springs across the US, on one map.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#14271e", viewportFit: "cover" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  preconnect("https://s3.amazonaws.com", { crossOrigin: "anonymous" });
  preconnect("https://tiles.openfreemap.org", { crossOrigin: "anonymous" });
  return (
    <html lang="en" className={`${geist.variable} ${park.variable}`}>
      <body className="h-[100dvh] overflow-hidden font-sans antialiased">{children}</body>
    </html>
  );
}
