import "./globals.css";
export const metadata = {
  title: "Tele Helper · 원격 지원",
  description: "가족의 휴대전화 화면을 함께 보며 안내합니다.",
  icons: { icon: "/favicon.svg" },
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
