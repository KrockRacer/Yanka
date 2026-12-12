import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import {
  Code2,
  GraduationCap,
  History,
  Landmark,
  Languages,
  MonitorSmartphone,
  Newspaper,
  Palette,
  PenLine,
} from 'lucide-react'
import { useSettings } from '../contexts/SettingsContext'
import { serviceFeatures } from '../firebase'
import { getPageText } from '../i18n.pages'

const BLOCK_ICONS = [
  [Languages, Landmark, Newspaper],
  [MonitorSmartphone, History, Palette],
  [GraduationCap, PenLine, Code2],
] as const

const BLOCK_ILLUSTRATIONS = [
  { slug: 'about-greeting', edge: '#deddd9' },
  { slug: 'about-cafe', edge: '#c5b2aa' },
  { slug: 'about-room', edge: '#d2c7b4' },
] as const

const IMAGE_SIZES = '(max-width: 900px) calc(100vw - 40px), 486px'

export default function AboutPage() {
  const { settings } = useSettings()
  const text = getPageText(settings.language)
  const sources = text.aboutSources
  const sourceStatus = serviceFeatures
    ? [
        serviceFeatures.knowledge_enabled ? sources.wikiOn : sources.wikiOff,
        serviceFeatures.language_rules_enabled ? sources.rulesOn : sources.rulesOff,
      ].join(' ')
    : sources.unknown
  const pageRef = useRef<HTMLElement>(null)

  useEffect(() => {
    const root = pageRef.current
    if (!root) return

    const blocks = Array.from(root.querySelectorAll<HTMLElement>('[data-about-reveal]'))
    blocks.forEach((block) => block.classList.remove('about-block-pending'))

    if (!settings.animations || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return
    }
    if (!('IntersectionObserver' in window)) return

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return
          entry.target.classList.remove('about-block-pending')
          observer.unobserve(entry.target)
        })
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.12 },
    )

    blocks.forEach((block) => {
      if (block.getBoundingClientRect().top <= window.innerHeight * 0.9) return
      block.classList.add('about-block-pending')
      observer.observe(block)
    })

    return () => observer.disconnect()
  }, [settings.animations, settings.language])

  return (
    <section className="about-page" ref={pageRef}>
      <header className="about-intro">
        <span className="public-eyebrow">{text.aboutEyebrow}</span>
        <h1>{text.aboutTitle}</h1>
        <p className="about-lead">{text.aboutLead}</p>
      </header>

      <div className="about-blocks">
        {text.aboutBlocks.map((block, index) => {
          const Icons = BLOCK_ICONS[index] ?? BLOCK_ICONS[0]
          const illustration = BLOCK_ILLUSTRATIONS[index] ?? BLOCK_ILLUSTRATIONS[0]
          const basePath = `/illustrations/${illustration.slug}`

          return (
            <article
              className={`about-block${index === 1 ? ' about-block-reverse' : ''}`}
              data-about-reveal
              key={block.title}
            >
              <div className="about-figure" style={{ backgroundColor: illustration.edge }}>
                <picture>
                  <source
                    type="image/avif"
                    srcSet={`${basePath}-640.avif 640w, ${basePath}-1024.avif 1024w`}
                    sizes={IMAGE_SIZES}
                  />
                  <source
                    type="image/webp"
                    srcSet={`${basePath}-640.webp 640w, ${basePath}-1024.webp 1024w`}
                    sizes={IMAGE_SIZES}
                  />
                  <img
                    src={`${basePath}-640.webp`}
                    alt={block.alt}
                    width={640}
                    height={640}
                    sizes={IMAGE_SIZES}
                    loading={index === 0 ? 'eager' : 'lazy'}
                    fetchPriority={index === 0 ? 'high' : 'auto'}
                    decoding="async"
                  />
                </picture>
              </div>

              <div className="about-copy">
                <span className="about-number" aria-hidden="true">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <h2>{block.title}</h2>
                <p>{block.text}</p>
                <ul className="about-points">
                  {block.points.map((point, pointIndex) => {
                    const Icon = Icons[pointIndex] ?? Icons[0]
                    return (
                      <li key={point}>
                        <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
                        <span>{point}</span>
                      </li>
                    )
                  })}
                </ul>
                {index === 0 && <p className="about-sources">{sourceStatus}</p>}
              </div>
            </article>
          )
        })}
      </div>

      <div className="about-actions">
        <Link className="button-primary" to="/chat">{text.landingStart}</Link>
        <Link className="button-secondary" to="/">{text.aboutBack}</Link>
      </div>
    </section>
  )
}
