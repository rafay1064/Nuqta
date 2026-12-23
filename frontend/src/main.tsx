import '@fontsource-variable/mona-sans/standard.css'
import '@fontsource-variable/jetbrains-mono/wght.css'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import './styles/base.css'
import './styles/ui.css'
import './styles/views.css'

createRoot(document.getElementById('root')!).render(<App />)
