import { Link, NavLink, Route, Routes } from "react-router-dom";
import {
  LibraryIcon,
  QueueIcon,
  SearchIcon,
  SettingsIcon,
} from "./components/Icons";
import { JobsPage } from "./pages/JobsPage";
import { LibraryPage } from "./pages/LibraryPage";
import { ReviewPage } from "./pages/ReviewPage";
import { SearchPage } from "./pages/SearchPage";
import { SettingsPage } from "./pages/SettingsPage";

const DESTINATIONS = [
  { to: "/", label: "Buscar", icon: SearchIcon, end: true },
  { to: "/library", label: "Biblioteca", icon: LibraryIcon },
  { to: "/jobs", label: "Processos", icon: QueueIcon },
  { to: "/settings", label: "Ajustes", icon: SettingsIcon },
];

export function App() {
  return (
    <>
      <a className="skip-link" href="#conteudo">Ir para o conteúdo</a>
      <header className="site-header">
        <Link className="brand" to="/">
          <img className="mark" src="/Deejay.png" alt="DeeJay" />
          <span className="brand-name">DeeJay</span>
        </Link>
        <nav aria-label="Principal">
          {DESTINATIONS.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}>
              <Icon />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </header>
      <main id="conteudo">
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
