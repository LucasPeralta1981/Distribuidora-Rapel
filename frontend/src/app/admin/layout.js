import AdminNav from "../../components/AdminNav";
import GuardiaSesionAdmin from "../../components/GuardiaSesionAdmin";

export const metadata = {
  title: "Panel de administración",
  robots: { index: false, follow: false },
};

export default function AdminLayout({ children }) {
  return (
    <>
      <GuardiaSesionAdmin />
      <AdminNav />
      {children}
    </>
  );
}
