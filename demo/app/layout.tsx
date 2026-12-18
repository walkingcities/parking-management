import "./globals.css";
export const metadata = {
  title: "Walking Cities Parking · Live demo",
  description:
    "Try a fictional community as a resident, patrol agent, board member or manager.",
  robots: { index: false, follow: false },
  icons: { icon: "/favicon.svg" },
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
