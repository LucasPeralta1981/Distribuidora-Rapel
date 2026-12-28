import { Inter, Manrope } from "next/font/google";
import "./globals.css";
import Encabezado from "../components/Encabezado";
import PiePagina from "../components/PiePagina";
import WhatsAppFlotante from "../components/WhatsAppFlotante";
import RegistroActividad from "../components/RegistroActividad";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const manrope = Manrope({
  subsets: ["latin"],
  variable: "--font-manrope",
  display: "swap",
});

export const metadata = {
  title: {
    default: "R.A.P.E.L | Herramientas, lubricantes, neumáticos y repuestos",
    template: "%s | R.A.P.E.L",
  },
  description:
    "Herramientas, lubricantes, neumáticos y repuestos en Tandil. Comprá online o consultanos por WhatsApp.",
  applicationName: "R.A.P.E.L",
};

export const viewport = {
  themeColor: "#ffffff",
  colorScheme: "light",
};

export default function RootLayout({ children }) {
  return (
    <html lang="es-AR" className={`${inter.variable} ${manrope.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col bg-[var(--fondo)] text-slate-800">
        <Encabezado />
        <div className="flex-1">{children}</div>
        <PiePagina />
        <WhatsAppFlotante />
        <RegistroActividad />
      </body>
    </html>
  );
}
