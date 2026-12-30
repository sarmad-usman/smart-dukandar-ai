import { Route, Routes } from "react-router-dom";
import { PageHeader } from "../../ui";
import { useT } from "../../i18n";
import { FeedbackList, SystemStatus } from "./Service";
import Overview from "./Overview";
import Registrations from "./Registrations";
import Shops from "./Shops";
import Plans from "./Plans";
import Insights from "./Insights";
import Audit from "./Audit";
import "../udhaar/udhaar.css";

function Feedback() { const t = useT(); return <div className="page"><PageHeader title={t("adm.nav.feedback")} /><FeedbackList /></div>; }
function System() { const t = useT(); return <div className="page"><PageHeader title={t("adm.nav.system")} /><SystemStatus /></div>; }

export default function Admin() {
  return (
    <Routes>
      <Route index element={<Overview />} />
      <Route path="registrations" element={<Registrations />} />
      <Route path="shops" element={<Shops />} />
      <Route path="plans" element={<Plans />} />
      <Route path="insights" element={<Insights />} />
      <Route path="feedback" element={<Feedback />} />
      <Route path="system" element={<System />} />
      <Route path="audit" element={<Audit />} />
    </Routes>
  );
}
