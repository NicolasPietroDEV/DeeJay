import { Link, Route, Routes } from "react-router-dom";
import { JobsPage } from "./pages/JobsPage";
import { LibraryPage } from "./pages/LibraryPage";
import { ReviewPage } from "./pages/ReviewPage";
import { SearchPage } from "./pages/SearchPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  return (
    <>
      <header>
        <img src="/Deejay.png" alt="DeeJay" />
        <nav>
          <Link to="/">Buscar</Link>
          <Link to="/library">Biblioteca</Link>
          <Link to="/jobs">Processos</Link>
          <Link to="/settings">Ajustes</Link>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/review/:mbid" element={<ReviewPage />} />
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/jobs" element={<JobsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </main>
    </>
  );
}
