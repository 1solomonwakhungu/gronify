import type { Metadata, Viewport } from "next";
import "@primer/react-brand/fonts/fonts.css";
import "@primer/react-brand/lib/css/main.css";
import "./globals.css";
import { Providers } from "./providers";
import {
  homeDescription,
  homeTitle,
  siteStructuredData,
  siteUrl,
} from "./seo-data";

export const viewport: Viewport = {
  themeColor: "#0a0a0f",
  colorScheme: "dark",
};

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: homeTitle,
  description: homeDescription,
  applicationName: "Gronify",
  category: "developer tools",
  authors: [
    { name: "Solomon Wakhungu", url: "https://github.com/1solomonwakhungu" },
  ],
  creator: "Solomon Wakhungu",
  keywords: [
    "gronify",
    "gron alternative",
    "streaming JSON grep",
    "JSONL CLI tool",
    "constant memory JSON flattener",
    "grep nested JSON",
    "AI agent JSON tool",
    "search JSON command line",
    "flatten JSON",
    "jq alternative",
    "ungron",
    "NDJSON CLI",
  ],
  alternates: {
    canonical: siteUrl,
  },
  verification: {
    google: "xyVGHAcB_FRi2uCmXvTCCamJ9joip8AgsBtQp9dMrXs",
    other: {
      "msvalidate.01": "1631CA4303F0822BAA029D7DBDACFD1D",
    },
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-video-preview": -1,
      "max-image-preview": "large",
      "max-snippet": -1,
    },
  },
  openGraph: {
    title: homeTitle,
    description: homeDescription,
    url: siteUrl,
    siteName: "Gronify",
    locale: "en_US",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: homeTitle,
    description: homeDescription,
  },
};

// The header grows when enlarged text wraps it. This reports its height to the
// scroll margin in globals.css, first while the page loads so that a link to a
// section already lands below it, then whenever the page changes size.
const reportHeaderHeight = `(() => {
  const report = () => {
    const header = document.querySelector("header");
    if (header) document.body.style.setProperty("--site-header-height", header.clientHeight + "px");
  };
  report();
  new ResizeObserver(report).observe(document.body);
})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-color-mode="dark">
      <body suppressHydrationWarning>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify(siteStructuredData).replace(/</g, "\\u003c"),
          }}
        />
        <Providers>{children}</Providers>
        <script dangerouslySetInnerHTML={{ __html: reportHeaderHeight }} />
      </body>
    </html>
  );
}
