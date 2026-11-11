import { NavLink, Route, Routes } from "react-router-dom";
import { JobsPage } from "./pages/JobsPage";
import { LibraryPage } from "./pages/LibraryPage";
import { ReviewPage } from "./pages/ReviewPage";
import { SearchPage } from "./pages/SearchPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  return (
    <>
      <header>
        <img className="mark" src="/Deejay.png" alt="DeeJay" />
        <nav>
          <NavLink to="/" end>Buscar</NavLink>
          <NavLink to="/library">Biblioteca</NavLink>
          <NavLink to="/jobs">Processos</NavLink>
          <NavLink to="/settings">Ajustes</NavLink>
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
