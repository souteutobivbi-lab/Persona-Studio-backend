import './Page.css'

const LORA_STYLES = [
  { name: 'Cinematic Gold',  desc: 'Rich golden tones, warm shadows, film-like contrast',      swatch: 'linear-gradient(135deg,#B8860B,#FFD700,#8B6914)' },
  { name: 'Blue Hour',       desc: 'Cool twilight blues, urban atmosphere, moody depth',       swatch: 'linear-gradient(135deg,#1a1a4e,#4169E1,#87CEEB)' },
  { name: 'Warm Terracotta', desc: 'Mediterranean warmth, earthy reds and sandy neutrals',    swatch: 'linear-gradient(135deg,#8B4513,#D2691E,#F4A460)' },
  { name: 'Midnight Luxury', desc: 'Deep blacks, sapphire highlights, ultra-premium finish',  swatch: 'linear-gradient(135deg,#0d0d0d,#1a1a4e,#4169E1)' },
  { name: 'Editorial White', desc: 'Clean minimalist whites, architectural precision',         swatch: 'linear-gradient(135deg,#F8F8F8,#E0E0E0,#C0C0C0)' },
  { name: 'Violet Dusk',     desc: 'Twilight purples, dusk pinks, sophisticated drama',       swatch: 'linear-gradient(135deg,#4B0082,#8B00FF,#FF69B4)' },
]

export default function Styles() {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Visual styles</h1>
          <p className="page-sub">LoRA fingerprints that define the look of your content.</p>
        </div>
      </div>

      <div style={{ display:'grid', gridTemplateColumns:'repeat(auto-fill, minmax(260px, 1fr))', gap:20 }}>
        {LORA_STYLES.map(s => (
          <div key={s.name} className="card" style={{ overflow:'hidden' }}>
            <div style={{ height:120, background:s.swatch, borderRadius:'var(--radius) var(--radius) 0 0' }} />
            <div style={{ padding:'16px 20px' }}>
              <div style={{ fontWeight:700, fontSize:15, marginBottom:4 }}>{s.name}</div>
              <div style={{ fontSize:13, color:'var(--fg-muted)', lineHeight:1.5 }}>{s.desc}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
