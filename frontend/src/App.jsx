import { useEffect, useState } from 'react'
import { Navigate, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { BarChart, Bar, PieChart, Pie, Cell, ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import { LayoutDashboard, Upload, BookOpen, FileQuestion, BarChart3, CalendarDays, MessageSquareText, Library, LogOut, Menu, X, CheckCircle2, AlertCircle, Trash2 } from 'lucide-react'
import api from './services/api'

const COLORS = ['#2563eb', '#f59e0b', '#10b981', '#94a3b8']

function App() {
  const [token, setToken] = useState(localStorage.getItem('gapfinder_token'))
  const [student, setStudent] = useState(() => JSON.parse(localStorage.getItem('gapfinder_student') || 'null'))
  const [toast, setToast] = useState('')

  const notify = (message) => { setToast(message); setTimeout(() => setToast(''), 3200) }
  const logout = () => { localStorage.removeItem('gapfinder_token'); localStorage.removeItem('gapfinder_student'); setToken(null); setStudent(null) }

  if (!token) return <><Login onLogin={(t, s) => { setToken(t); setStudent(s); localStorage.setItem('gapfinder_token', t); localStorage.setItem('gapfinder_student', JSON.stringify(s)) }} />{toast && <Toast text={toast} />}</>

  return <Shell student={student} onLogout={logout} notify={notify}><Routes>
    <Route path="/" element={<Dashboard notify={notify} />} />
    <Route path="/upload" element={<UploadPage notify={notify} />} />
    <Route path="/topics" element={<TopicsPage notify={notify} />} />
    <Route path="/past-papers" element={<PastPapersPage notify={notify} />} />
    <Route path="/quiz" element={<QuizPage notify={notify} />} />
    <Route path="/gaps" element={<GapsPage />} />
    <Route path="/revision" element={<RevisionPage notify={notify} />} />
    <Route path="/chat" element={<ChatPage />} />
    <Route path="/documents" element={<DocumentsPage notify={notify} />} />
    <Route path="*" element={<Navigate to="/" />} />
  </Routes>{toast && <Toast text={toast} />}</Shell>
}

function Login({ onLogin }) {
  const [email, setEmail] = useState('student@demo.com')
  const [password, setPassword] = useState('demo123')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const submit = async (event) => {
    event.preventDefault(); setLoading(true); setError('')
    try { const { data } = await api.post('/auth/login', { email, password }); onLogin(data.access_token, data.student) }
    catch (e) { setError(e.response?.data?.detail || 'Unable to connect to the backend.') }
    finally { setLoading(false) }
  }
  return <div className="login-page"><section className="login-brand"><div className="brand-mark">GF</div><h1>GapFinder <span>AI</span></h1><p>Find the gaps. Strengthen what matters.</p></section><form className="login-card" onSubmit={submit}><h2>Welcome back</h2><p className="muted">Sign in to your learning workspace</p>{error && <div className="alert error"><AlertCircle size={16}/>{error}</div>}<label>Email</label><input type="email" value={email} onChange={e => setEmail(e.target.value)} required /><label>Password</label><input type="password" value={password} onChange={e => setPassword(e.target.value)} required /><button className="primary" disabled={loading}>{loading ? 'Signing in...' : 'Sign in'}</button><div className="demo-note">Demo: student@demo.com / demo123</div></form></div>
}

function Shell({ student, onLogout, children }) {
  const [open, setOpen] = useState(false)
  const links = [
    ['/', LayoutDashboard, 'Dashboard'], ['/upload', Upload, 'Upload Materials'], ['/documents', Library, 'Documents'], ['/topics', BookOpen, 'Syllabus Topics'], ['/past-papers', FileQuestion, 'Past Papers'], ['/quiz', CheckCircle2, 'Diagnostic Quiz'], ['/gaps', BarChart3, 'Knowledge Gaps'], ['/revision', CalendarDays, 'Revision Plan'], ['/chat', MessageSquareText, 'Topic AI Chat']
  ]
  return <div className="app-shell"><aside className={open ? 'sidebar open' : 'sidebar'}><div className="side-brand"><div className="brand-mark small">GF</div><strong>GapFinder</strong><button className="mobile-close" onClick={() => setOpen(false)}><X/></button></div><nav>{links.map(([to, Icon, label]) => <NavLink key={to} to={to} onClick={() => setOpen(false)} className={({isActive}) => isActive ? 'nav-link active' : 'nav-link'}><Icon size={18}/>{label}</NavLink>)}</nav><div className="profile"><div className="avatar">{student?.name?.[0] || 'S'}</div><div><strong>{student?.name}</strong><span>{student?.email}</span></div><button title="Logout" onClick={onLogout}><LogOut size={18}/></button></div></aside><main className="main"><header className="topbar"><button className="menu-button" onClick={() => setOpen(true)}><Menu/></button><span>Student workspace</span></header><div className="content">{children}</div></main></div>
}

function Toast({ text }) { return <div className="toast"><CheckCircle2 size={17}/>{text}</div> }
function PageHead({ title, subtitle, action }) { return <div className="page-head"><div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{action}</div> }
function Empty({ title, text }) { return <div className="empty"><div className="empty-icon"><BookOpen/></div><h3>{title}</h3><p>{text}</p></div> }

function Dashboard({ notify }) {
  const [data, setData] = useState(null); const [error, setError] = useState('')
  useEffect(() => { api.get('/api/dashboard').then(r => setData(r.data)).catch(e => setError(e.response?.data?.detail || 'Could not load dashboard')) }, [])
  if (error) return <div className="alert error">{error}</div>; if (!data) return <div className="loading">Loading dashboard...</div>
  const gapData = ['Weak','Medium','Strong','Not Assessed'].map(name => ({ name, value: data.gaps.filter(g => g.status === name).length }))
  return <><PageHead title={`Good to see you, ${data.student.name}`} subtitle="Here is where your learning stands today." /><div className="metrics"><Metric title="Total topics" value={data.total_topics}/><Metric title="Topics assessed" value={data.topics_assessed}/><Metric title="Weak topics" value={data.weak_topics} tone="red"/><Metric title="Strong topics" value={data.strong_topics} tone="green"/><Metric title="Average score" value={`${data.average_score}%`}/></div>{data.gaps.length === 0 ? <Empty title="Start with an upload" text="Upload a syllabus and study materials to unlock topics, quizzes, and gap analysis."/> : <div className="chart-grid"><ChartCard title="Topic progress"><ResponsiveContainer width="100%" height={260}><BarChart data={data.gaps}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="topic_name" hide/><YAxis domain={[0,100]} /><Tooltip/><Bar dataKey="score" fill="#2563eb" radius={[4,4,0,0]} /></BarChart></ResponsiveContainer></ChartCard><ChartCard title="Knowledge gap status"><ResponsiveContainer width="100%" height={260}><PieChart><Pie data={gapData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={3}>{gapData.map((_, i) => <Cell key={i} fill={COLORS[i]}/>)}</Pie><Tooltip/></PieChart></ResponsiveContainer></ChartCard></div>}<div className="dashboard-grid"><ChartCard title="Recent quiz attempts">{data.recent_attempts.length ? data.recent_attempts.map(r => <div className="attempt-row" key={r.id}><span>{r.topic_name || 'Topic'}</span><strong>{r.score}%</strong></div>) : <p className="muted">No quiz attempts yet.</p>}</ChartCard><ChartCard title="Revision summary">{data.revision_summary.length ? data.revision_summary.map(r => <div className="attempt-row" key={r.id}><span>Day {r.day}: {r.topic_name}</span><strong>{r.priority}</strong></div>) : <p className="muted">Generate a revision plan after assessment.</p>}</ChartCard></div></>
}
function Metric({title,value,tone}) { return <div className={`metric ${tone || ''}`}><span>{title}</span><strong>{value}</strong></div> }
function ChartCard({title,children}) { return <section className="chart-card"><h3>{title}</h3>{children}</section> }

function UploadPage({ notify }) {
  const [type, setType] = useState('syllabus'); const [file, setFile] = useState(null); const [busy, setBusy] = useState(false); const [message, setMessage] = useState('')
  const upload = async (e) => { e.preventDefault(); if (!file) return; setBusy(true); setMessage(''); const form = new FormData(); form.append('document_type', type); form.append('file', file); try { const r = await api.post('/api/documents/upload', form); setMessage(r.data.duplicate ? 'This file was already uploaded.' : 'Document uploaded and processed.'); notify(r.data.duplicate ? 'Duplicate document skipped' : 'Document uploaded') } catch(e) { setMessage(e.response?.data?.detail || 'Upload failed.') } finally { setBusy(false) } }
  return <><PageHead title="Upload materials" subtitle="Add syllabi, study notes, and previous papers."/><div className="upload-layout"><form className="panel upload-panel" onSubmit={upload}><label>Document type</label><select value={type} onChange={e=>setType(e.target.value)}><option value="syllabus">Syllabus PDF</option><option value="study">Study material (PDF/TXT)</option><option value="past_paper">Previous question paper (PDF/TXT)</option></select><label>Choose file</label><input type="file" accept={type === 'study' || type === 'past_paper' ? '.pdf,.txt' : '.pdf'} onChange={e=>setFile(e.target.files[0])}/><button className="primary" disabled={busy || !file}>{busy ? 'Processing...' : 'Upload and process'}</button>{message && <div className="alert">{message}</div>}</form><section className="panel guide"><h3>Processing guide</h3><p>PDF text is extracted page-by-page. TXT files are indexed as page 1. Files are chunked with overlap and stored for retrieval.</p></section></div></>
}

function DocumentsPage({ notify }) {
  const [docs,setDocs]=useState([]); const [loading,setLoading]=useState(true)
  const load=()=>api.get('/api/documents').then(r=>setDocs(r.data)).finally(()=>setLoading(false)); useEffect(()=>{load()},[])
  const remove=async id=>{await api.delete(`/api/documents/${id}`); setDocs(d=>d.filter(x=>x.id!==id)); notify('Document deleted')}
  return <><PageHead title="Documents" subtitle="Manage uploaded source materials."/><div className="panel"><div className="table-wrap">{loading?<p>Loading...</p>:docs.length?<table><thead><tr><th>Filename</th><th>Type</th><th>Status</th><th></th></tr></thead><tbody>{docs.map(d=><tr key={d.id}><td>{d.filename}</td><td>{d.document_type.replace('_',' ')}</td><td><span className={`status ${d.status}`}>{d.status}</span></td><td><button className="icon-button danger" onClick={()=>remove(d.id)}><Trash2 size={16}/></button></td></tr>)}</tbody></table>:<Empty title="No documents yet" text="Upload a syllabus or study material to begin."/>}</div></div></>
}

function TopicsPage({ notify }) {
  const [topics,setTopics]=useState([]); const [docs,setDocs]=useState([]); const [busy,setBusy]=useState(false)
  const load=()=>api.get('/api/topics').then(r=>setTopics(r.data)); useEffect(()=>{load();api.get('/api/documents').then(r=>setDocs(r.data.filter(d=>d.document_type==='syllabus')))},[])
  const extract=async(docId)=>{setBusy(true);try{const r=await api.post(`/api/syllabus/${docId}/extract`);setTopics(r.data.topics);notify(`Extracted ${r.data.created} new topics`)}catch(e){notify(e.response?.data?.detail||'Syllabus extraction failed')}finally{setBusy(false)}}
  const remove=async(id)=>{await api.delete(`/api/topics/${id}`);load();notify('Topic deleted')}
  return <><PageHead title="Syllabus topics" subtitle="Review topics found in your uploaded syllabus."/><div className="action-row"><select id="syllabusSelect"><option value="">Choose syllabus</option>{docs.map(d=><option key={d.id} value={d.id}>{d.filename}</option>)}</select><button className="primary" disabled={busy} onClick={()=>{const id=document.getElementById('syllabusSelect').value;if(id)extract(id);else notify('Choose a syllabus first')}}>{busy?'Extracting...':'Extract topics'}</button></div><div className="topic-grid">{topics.length?topics.map(t=><article className="topic-card" key={t.id}><div><span>{t.unit||'Syllabus topic'}</span><h3>{t.name}</h3><p>{t.description||t.subtopic||'No description available.'}</p></div><button className="icon-button danger" onClick={()=>remove(t.id)}><Trash2 size={16}/></button></article>):<Empty title="No syllabus topics" text="Upload a syllabus PDF, then extract topics from it."/>}</div></>
}

function PastPapersPage({ notify }) {
  const [data,setData]=useState({questions:[],weights:[]}); const [busy,setBusy]=useState(false)
  useEffect(()=>{async function load(){const [q,w]=await Promise.all([api.get('/api/past-papers/questions'),api.get('/api/topics')]);setData(d=>({...d,questions:q.data,topics:w.data}))}load()},[])
  const analyze=async()=>{setBusy(true);try{const r=await api.post('/api/past-papers/analyze');setData(r.data);notify('Past papers analyzed')}catch(e){notify(e.response?.data?.detail||'Analysis failed')}finally{setBusy(false)}}
  return <><PageHead title="Past paper analysis" subtitle="Question patterns and estimated topic importance." action={<button className="primary" onClick={analyze} disabled={busy}>{busy?'Analyzing...':'Analyze papers'}</button>}/><div className="weight-list">{data.weights?.length?data.weights.map(w=><div className="weight-row" key={w.topic_id}><span>{w.topic_name}</span><div className="weight-bar"><i style={{width:`${w.weight||0}%`}}/></div><strong>{w.weight==null?'Unavailable':`${w.weight}%`}</strong></div>):<p className="muted">Exam weight is unavailable until a past paper is analyzed.</p>}</div><div className="panel"><h3>Extracted questions</h3>{data.questions?.length?<div className="table-wrap"><table><thead><tr><th>Question</th><th>Topic</th><th>Marks</th></tr></thead><tbody>{data.questions.map(q=><tr key={q.id}><td>{q.question_text}</td><td>{q.topic_name||'Unmapped'}</td><td>{q.marks??'Not stated'}</td></tr>)}</tbody></table></div>:<p className="muted">No extracted questions yet.</p>}</div></>
}

function QuizPage({ notify }) {
  const [topics,setTopics]=useState([]); const [topicId,setTopicId]=useState(''); const [count,setCount]=useState(5); const [difficulty,setDifficulty]=useState('medium'); const [questions,setQuestions]=useState([]); const [answers,setAnswers]=useState({}); const [result,setResult]=useState(null); const [busy,setBusy]=useState(false)
  useEffect(()=>{async function loadTopics(){const r=await api.get('/api/topics');setTopics(r.data);if(r.data[0])setTopicId(String(r.data[0].id))}loadTopics()},[])
  const start=async()=>{setBusy(true);setResult(null);try{const r=await api.post('/api/quiz/generate',{topic_id:Number(topicId),count,difficulty});setQuestions(r.data.questions);setAnswers({})}catch(e){notify(e.response?.data?.detail||'Quiz could not be generated')}finally{setBusy(false)}}
  const submit=async()=>{setBusy(true);try{const r=await api.post('/api/quiz/submit',{topic_id:Number(topicId),difficulty,answers:questions.map(q=>({question_id:q.id,answer:answers[q.id]||''}))});setResult(r.data)}catch(e){notify(e.response?.data?.detail||'Submission failed')}finally{setBusy(false)}}
  return <><PageHead title="Diagnostic quiz" subtitle="Test understanding using only your uploaded material."/><div className="quiz-controls"><select value={topicId} onChange={e=>setTopicId(e.target.value)}><option value="">Select topic</option>{topics.map(t=><option key={t.id} value={t.id}>{t.name}</option>)}</select><select value={difficulty} onChange={e=>setDifficulty(e.target.value)}><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option></select><select value={count} onChange={e=>setCount(Number(e.target.value))}>{[3,5,8,10].map(n=><option key={n} value={n}>{n} questions</option>)}</select><button className="primary" onClick={start} disabled={!topicId||busy}>{busy?'Working...':'Start quiz'}</button></div>{result?<div className="panel"><h2>Quiz result: {result.score}%</h2>{result.results.map((r,i)=><div className="result-item" key={r.question_id}><span className={r.is_correct?'correct':'incorrect'}>{r.is_correct?'Correct':'Needs review'}</span><strong>{i+1}. {questions.find(q=>q.id===r.question_id)?.question_text}</strong><p>{r.explanation}</p>{r.expected_answer&&<p><b>Expected:</b> {r.expected_answer}</p>}<small>{r.citations?.map(c=>`${c.filename}${c.page_number?` p. ${c.page_number}`:''}`).join(', ')}</small></div>)}</div>:questions.length?<div className="question-list">{questions.map((q,i)=><section className="question-card" key={q.id}><h3>{i+1}. {q.question_text}</h3>{q.question_type==='multiple_choice'?q.options.map(option=><label className="option" key={option}><input type="radio" name={q.id} value={option} checked={answers[q.id]===option} onChange={()=>setAnswers(a=>({...a,[q.id]:option}))}/>{option}</label>):<textarea value={answers[q.id]||''} onChange={e=>setAnswers(a=>({...a,[q.id]:e.target.value}))} placeholder="Write your answer..."/>}<div className="citation-row">{q.citations?.map((c,j)=><span key={j}>{c.filename}{c.page_number?` p. ${c.page_number}`:''}</span>)}</div></section>)}<button className="primary" onClick={submit} disabled={busy}>{busy?'Evaluating...':'Submit answers'}</button></div>:<Empty title="Choose a topic and start" text="Quiz questions will be grounded in the relevant uploaded study material."/>}</>
}

function GapsPage() {
  const [data,setData]=useState(null); useEffect(()=>{async function loadGaps(){const r=await api.get('/api/gaps');setData(r.data)}loadGaps()},[])
  if(!data)return <div className="loading">Loading...</div>
  return <><PageHead title="Knowledge gaps" subtitle="Classification uses completed quiz performance, not assumptions."/><div className="gap-list">{data.topics.length?data.topics.map(t=><article className="gap-card" key={t.topic_id}><div><span className={`status ${t.status.toLowerCase().replace(' ','-')}`}>{t.status}</span><h3>{t.topic_name}</h3><p>{t.reason}</p><small>{t.recommended_action}</small></div><div className="gap-score"><strong>{t.score==null?'—':`${t.score}%`}</strong><span>{t.attempt_count} attempts</span></div></article>):<Empty title="No topics assessed" text="Upload a syllabus and take a quiz to generate your gap report."/>}</div></>
}

function RevisionPage({ notify }) {
  const [tasks,setTasks]=useState([]); const [hours,setHours]=useState(2); const [days,setDays]=useState(7); const [busy,setBusy]=useState(false)
  const load=()=>api.get('/api/revision').then(r=>setTasks(r.data)); useEffect(()=>{load()},[])
  const generate=async()=>{setBusy(true);try{const r=await api.post('/api/revision/generate',{hours_per_day:Number(hours),days_until_exam:Number(days)});setTasks(r.data.tasks);notify('Revision plan updated')}catch(e){notify(e.response?.data?.detail||'Could not generate plan')}finally{setBusy(false)}}
  return <><PageHead title="Revision plan" subtitle="A practical schedule based on gap status and exam weight."/><div className="revision-controls"><label>Study time / day<select value={hours} onChange={e=>setHours(e.target.value)}>{[1,1.5,2,3,4].map(n=><option key={n}>{n}</option>)}</select></label><label>Days until exam<input type="number" min="1" max="30" value={days} onChange={e=>setDays(e.target.value)}/></label><button className="primary" onClick={generate} disabled={busy}>{busy?'Planning...':'Generate plan'}</button></div><div className="timeline">{tasks.length?tasks.map(t=><article className="task" key={t.id}><div className="day">Day {t.day}</div><div><span className={`status ${t.priority.toLower}`}>{t.priority} priority</span><h3>{t.topic_name}</h3><p>{t.activity}</p><small>{t.reason}</small></div><strong>{t.estimated_minutes} min</strong></article>):<Empty title="No revision tasks" text="Generate a plan after uploading topics and completing assessments."/>}</div></>
}

function ChatPage() {
  const [topics,setTopics]=useState([]); const [topic,setTopic]=useState(''); const [messages,setMessages]=useState([]); const [text,setText]=useState(''); const [busy,setBusy]=useState(false)
  useEffect(()=>{async function loadTopics(){const r=await api.get('/api/topics');setTopics(r.data)}loadTopics()},[])
  useEffect(()=>{async function loadHistory(){const r=topic?await api.get(`/api/chat/history?topic_id=${topic}`):await api.get('/api/chat/history');setMessages(r.data)}loadHistory()},[topic])
  const send=async(e)=>{e.preventDefault();if(!text.trim())return;setBusy(true);try{const r=await api.post('/api/chat',{topic_id:topic?Number(topic):null,message:text});setMessages(m=>[...m,{role:'user',content:text},{role:'assistant',content:r.data.answer,citations:r.data.citations}]);setText('')}catch(e){setMessages(m=>[...m,{role:'assistant',content:e.response?.data?.detail||'Chat request failed'}])}finally{setBusy(false)}}
  return <><PageHead title="Topic AI chat" subtitle="Ask grounded questions about your uploaded material."/><div className="chat-layout"><aside className="chat-topics"><label>Topic</label><select value={topic} onChange={e=>setTopic(e.target.value)}><option value="">All uploaded material</option>{topics.map(t=><option key={t.id} value={t.id}>{t.name}</option>)}</select></aside><section className="chat-panel"><div className="messages">{messages.length?messages.map((m,i)=><div className={`message ${m.role}`} key={i}><strong>{m.role==='user'?'You':'GapFinder AI'}</strong><p>{m.content}</p>{m.citations?.length?<div className="citation-row">{m.citations.map((c,j)=><span key={j}>{c.filename}{c.page_number?` p. ${c.page_number}`:''}</span>)}</div>:null}</div>):<Empty title="Ask a question" text="Choose a topic or search across all uploaded material."/>}</div><form className="chat-form" onSubmit={send}><input value={text} onChange={e=>setText(e.target.value)} placeholder="Ask for an explanation or example..."/><button className="primary" disabled={busy}>{busy?'Thinking...':'Send'}</button></form></section></div></>
}

export default App
