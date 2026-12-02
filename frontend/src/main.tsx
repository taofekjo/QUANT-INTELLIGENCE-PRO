import React from 'react'; import { createRoot } from 'react-dom/client'; import VideoReplica from './VideoReplica'; import './style.css'; if('serviceWorker' in navigator){window.addEventListener('load',()=>navigator.serviceWorker.register('/sw.js').catch(()=>{}));}
createRoot(document.getElementById('root')!).render(<React.StrictMode><VideoReplica/></React.StrictMode>);
