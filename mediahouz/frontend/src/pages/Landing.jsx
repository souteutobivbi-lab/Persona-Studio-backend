import { useNavigate } from 'react-router-dom'
import { useApp } from '../store/app'
import './Landing.css'

const NICHES = [
  { emoji: '🏠', label: 'Real estate', desc: 'Cinematic property tours' },
  { emoji: '💪', label: 'Fitness',     desc: 'Transformation & motivation' },
  { emoji: '✈️', label: 'Travel',      desc: 'Wanderlust storytelling' },
  { emoji: '🍽️', label: 'Food',        desc: 'Recipe & dining content' },
  { emoji: '💼', label: 'Business',    desc: 'Brand & leadership stories' },
  { emoji: '😂', label: 'Comedy',      desc: 'Deadpan relatable moments' },
]

const STEPS = [
  { n: '01', title: 'Pick a niche',   desc: 'Choose your content category and let MediaHouz understand your world.' },
  { n: '02', title: 'Build a persona', desc: 'Name your AI character, set their voice tone, visual style and recurring signature.' },
  { n: '03', title: 'Generate',        desc: 'Your pipeline runs in the background — cinematic scenes assembled automatically.' },
]

const PLANS = [
  { name: 'Starter',  price: '$0',   credits: '10 credits/mo',  features: ['4-scene videos', '2 personas', 'Fast model'] },
  { name: 'Creator',  price: '$29',  credits: '500 credits/mo', features: ['Unlimited scenes', '10 personas', 'All models', 'Script library'], highlight: true },
  { name: 'Agency',   price: '$99',  credits: '2,500 credits',  features: ['Everything in Creator', 'Unlimited personas', 'Priority generation', 'Team seats'] },
]

export default function Landing() {
  const navigate = useNavigate()
  const { toggleTheme, theme } = useApp()

  return (
    <div className="landing">
      {/* ── Nav ─────────────────────────────────────────────────────── */}
      <nav className="land-nav">
        <div className="land-logo">
          <span className="logo-m">M</span>
          MediaHouz
        </div>
        <div className="land-nav-actions">
          <button className="theme-toggle" onClick={toggleTheme}>{theme === 'dark' ? '☀' : '☾'}</button>
          <button className="btn btn-ghost" onClick={() => navigate('/login')}>Sign in</button>
          <button className="btn btn-primary" onClick={() => navigate('/register')}>Get started</button>
        </div>
      </nav>

      {/* ── Hero ─────────────────────────────────────────────────────── */}
      <section className="land-hero">
        <div className="hero-badge">AI-powered short-form video</div>
        <h1 className="hero-title">Your persona.<br />Your pipeline.<br /><span>Your audience.</span></h1>
        <p className="hero-sub">
          MediaHouz turns a single skill sheet into cinematic short-form content —
          real estate tours, fitness journeys, travel stories — with AI personas
          that keep your brand consistent across every scene.
        </p>
        <div className="hero-cta">
          <button className="btn btn-primary hero-btn" onClick={() => navigate('/register')}>
            Start for free
          </button>
          <button className="btn btn-ghost hero-btn" onClick={() => navigate('/login')}>
            Watch demo ▶
          </button>
        </div>
        <div className="hero-stats">
          <div className="stat"><strong>9 models</strong><span>Kling · Veo · Runway · Luma</span></div>
          <div className="stat-div" />
          <div className="stat"><strong>6 niches</strong><span>Real estate, fitness, travel…</span></div>
          <div className="stat-div" />
          <div className="stat"><strong>∞ personas</strong><span>AI characters with LoRA styles</span></div>
        </div>
      </section>

      {/* ── How it works ─────────────────────────────────────────────── */}
      <section className="land-section">
        <h2 className="section-title">How it works</h2>
        <div className="steps-grid">
          {STEPS.map(s => (
            <div key={s.n} className="step-card card">
              <div className="step-num">{s.n}</div>
              <h3 className="step-title">{s.title}</h3>
              <p className="step-desc">{s.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ── Niches ───────────────────────────────────────────────────── */}
      <section className="land-section land-section--dark">
        <h2 className="section-title">Built for every niche</h2>
        <div className="niches-grid">
          {NICHES.map(n => (
            <div key={n.label} className="niche-card">
              <div className="niche-emoji">{n.emoji}</div>
              <div className="niche-label">{n.label}</div>
              <div className="niche-desc">{n.desc}</div>
            </div>
          ))}
        </div>
      </section>

      {/* ── Pricing ──────────────────────────────────────────────────── */}
      <section className="land-section" id="pricing">
        <h2 className="section-title">Simple pricing</h2>
        <div className="pricing-grid">
          {PLANS.map(p => (
            <div key={p.name} className={['plan-card card', p.highlight && 'plan-highlight'].filter(Boolean).join(' ')}>
              {p.highlight && <div className="plan-badge">Most popular</div>}
              <div className="plan-name">{p.name}</div>
              <div className="plan-price">{p.price}<span>/month</span></div>
              <div className="plan-credits">{p.credits}</div>
              <ul className="plan-features">
                {p.features.map(f => <li key={f}>✓ {f}</li>)}
              </ul>
              <button
                className={['btn', p.highlight ? 'btn-primary' : 'btn-outline'].join(' ')}
                style={{ width: '100%', justifyContent: 'center' }}
                onClick={() => navigate('/register')}
              >
                Get started
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* ── Footer ───────────────────────────────────────────────────── */}
      <footer className="land-footer">
        <div className="land-logo" style={{ fontSize: '14px' }}>
          <span className="logo-m" style={{ width: 24, height: 24, fontSize: 12 }}>M</span>
          MediaHouz
        </div>
        <p>© 2025 MediaHouz. All rights reserved.</p>
      </footer>
    </div>
  )
}
