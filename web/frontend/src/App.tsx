import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";
import { AppProvider } from "@/context/AppContext";
import { DashboardPage } from "@/pages/DashboardPage";
import { BenchmarkQueriesPage } from "@/pages/BenchmarkQueriesPage";
import { ScalingRecommendationsPage } from "@/pages/ScalingRecommendationsPage";

export function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/comparison" element={<BenchmarkQueriesPage />} />
            <Route path="/scaling" element={<ScalingRecommendationsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;
