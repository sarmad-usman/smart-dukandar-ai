import { Navigate, Route, Routes } from "react-router-dom";
import Counter from "./Counter";
import Receipt from "./Receipt";

export default function CounterArea() {
  return (
    <Routes>
      <Route index element={<Counter />} />
      <Route path="receipt/:id" element={<Receipt />} />
      <Route path="*" element={<Navigate to="/counter" replace />} />
    </Routes>
  );
}
