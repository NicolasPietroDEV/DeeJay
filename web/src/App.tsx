import { Link, Route, Routes } from "react-router-dom";
import { ReviewPage } from "./pages/ReviewPage";
import { SearchPage } from "./pages/SearchPage";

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
          <Route path="/library" element={<h1>Biblioteca</h1>} />
          <Route path="/jobs" element={<h1>Processos</h1>} />
          <Route path="/settings" element={<h1>Ajustes</h1>} />
        </Routes>
      </main>
    </>
  );
}
