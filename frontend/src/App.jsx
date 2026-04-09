import { Routes, Route, Navigate } from "react-router-dom";
import AppLayout from "@/components/layout/AppLayout";
import GeneratorPage from "@/pages/Generator/GeneratorPage";
import HistoryPage   from "@/pages/History/HistoryPage";
import LibraryPage   from "@/pages/Library/LibraryPage";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Navigate to="/generate" replace />} />
        <Route path="/generate" element={<GeneratorPage />} />
        <Route path="/history"  element={<HistoryPage />} />
        <Route path="/library"  element={<LibraryPage />} />
        <Route path="*"         element={<Navigate to="/generate" replace />} />
      </Route>
    </Routes>
  );
}
