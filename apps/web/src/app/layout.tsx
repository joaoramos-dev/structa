import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Structa",
  description: "AI copilot for data migration",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
