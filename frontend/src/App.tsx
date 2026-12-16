import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Loading } from './components/ui'
import { AppProvider, useApp } from './lib/app-context'
import AssessmentHistory from './pages/AssessmentHistory'
import AssessmentReport from './pages/AssessmentReport'
import AssessmentRunner from './pages/AssessmentRunner'
import Notebook from './pages/Notebook'
import Plan from './pages/Plan'
import Progress from './pages/Progress'
import SettingsPage from './pages/Settings'
import Studio from './pages/Studio'
import TaskPage from './pages/TaskPage'
import Today from './pages/Today'
import Welcome from './pages/Welcome'
import WordBank from './pages/WordBank'

function Home() {
  const { settings } = useApp()
  if (!settings) return <Loading label="Connecting to the local backend…" />
  return settings.onboardingCompleted ? <Today /> : <Navigate to="/welcome" replace />
}

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/welcome" element={<Welcome />} />
            <Route path="/assessment/:id" element={<AssessmentRunner />} />
            <Route path="/assessment/:id/report" element={<AssessmentReport />} />
            <Route path="/assessments" element={<AssessmentHistory />} />
            <Route path="/plan" element={<Plan />} />
            <Route path="/task/:id" element={<TaskPage />} />
            <Route path="/studio/:type" element={<Studio />} />
            <Route path="/progress" element={<Progress />} />
            <Route path="/notebook" element={<Notebook />} />
            <Route path="/words" element={<WordBank />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </AppProvider>
  )
}
