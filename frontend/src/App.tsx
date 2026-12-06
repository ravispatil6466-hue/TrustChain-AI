import { Route, Routes } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import { NotFound, RequireAuth, RequireRole } from './components/RouteGuards'
import UploadDocuments from './pages/UploadDocuments'
import Settings from './pages/Settings'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Documents from './pages/Documents'
import DocumentDetail from './pages/DocumentDetail'
import Evidence from './pages/Evidence'
import Decisions from './pages/Decisions'
import DecisionDetail from './pages/DecisionDetail'
import Contradictions from './pages/Contradictions'
import Policies from './pages/Policies'
import Reviews from './pages/Reviews'
import Outcomes from './pages/Outcomes'
import Audit from './pages/Audit'
import Graph from './pages/Graph'
import Analytics from './pages/Analytics'
import Team from './pages/Team'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        <Route path="documents" element={<Documents />} />
        <Route path="documents/upload" element={<UploadDocuments />} />
        <Route path="documents/:id" element={<DocumentDetail />} />
        <Route path="evidence" element={<Evidence />} />
        <Route path="decisions" element={<Decisions />} />
        <Route path="decisions/:ref" element={<DecisionDetail />} />
        <Route path="contradictions" element={<Contradictions />} />
        <Route path="policies" element={<Policies />} />
        <Route path="reviews" element={<RequireRole roles={['admin', 'reviewer']}><Reviews /></RequireRole>} />
        <Route path="outcomes" element={<Outcomes />} />
        <Route path="audit" element={<RequireRole roles={['admin', 'reviewer']}><Audit /></RequireRole>} />
        <Route path="graph" element={<Graph />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="team" element={<RequireRole roles={['admin']}><Team /></RequireRole>} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
