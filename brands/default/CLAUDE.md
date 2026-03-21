# CW Social - Design-Regeln (Instagram / TikTok)

## Farben
- Dunkelblau: #1a5fa6 (Hauptfarbe, Vertrauen)
- Hellblau: #d4eaf7 (Hintergrund, Leichtigkeit)
- Orange: #f0901e (Akzente, CTAs, Stencil-Headlines)
- Weiß: #ffffff
- Textfarbe dunkel: #1a3d6e

## Tonalität
- Locker aber professionell
- Du-Ansprache
- Zielgruppe: junge Erwachsene, Familien, Social-Media-affin

## Schriften
- **Black Ops One** (Stencil): Für Headlines und Eyecatcher
  - Immer auf eigener Zeile (display: block), weil sie sehr breit läuft
  - Nur bei extrem kurzen Wörtern mit Montserrat in einer Zeile mischen
  - Immer uppercase
- **Montserrat Bold (700)**: Für Zwischenüberschriften, wichtige Texte
- **Montserrat Regular (400)**: Für Fließtext und Beschreibungen

## Format
- Instagram Portrait: 1080x1350px
- 5 Slides pro Carousel

## Slide-Aufbau
1. **Cover**: Hook + Headline (Stencil) + Subhook + Comic
2. **Content Bullets**: Header-Box (Dunkelblau, abgerundet) + Intro + 3 Bullet-Points mit Chevron-Icons
3. **Content Stats**: Große Zahlen (Stencil) + Labels + Fließtext + Highlight-Box (Orange) + Comic
4. **Content Checklist**: Headline mit Stencil-Keyword + Subtitle + 3 Checkmark-Items + Comic
5. **CTA**: Headline mit Stencil-Keyword + Body + Mini-Bullets + Sprechblase + Comic

## CTA-Slide
- Der Call-to-Action ist immer eine Sprechblase (mit CSS ::after Dreieck)
- Hintergrund der Sprechblase: Orange (#f0901e)
- Passt sich der Textgröße an (inline-block, align-self: flex-start)
- Sprechblase soll nicht die volle Breite einnehmen

## Comic-Figur
- 5 Emotionen: 1=lächelnd, 2=Arme verschränkt, 3=nachdenkend, 4=Glühbirne/Idee, 5=Achselzucken
- Immer unten rechts positioniert (position: absolute, bottom: 0, right: 20px)
- Text darf nicht mit der Comic-Figur überlappen (max-width beachten)

## Hintergründe pro Slide
- Cover: Dunkelblau (#1a5fa6)
- Content 1 (Bullets): Hellblau (#d4eaf7)
- Content 2 (Stats): Dunkelblau (#1a5fa6)
- Content 3 (Checklist): Hellblau (#d4eaf7)
- CTA: Hellblau (#d4eaf7)

## Dekorative Elemente
- Großes halbtransparentes Fragezeichen auf dem Cover (rechts oben)
- Chevron-Pfeile (>>) als Bullet-Icons und Deko-Elemente
- Header-Boxen mit abgerundeten Ecken (border-radius: 24px)

## Instagram Caption-Regeln
- Caption enthält vor den Hashtags: "👉 Klick auf den Link in der Bio oder kommentiere einfach mit "KEYWORD"!" (NICHT die URL!)
- Das KEYWORD wird pro Kampagne generiert (für ManyChat-Automatisierung)
- Reihenfolge: Caption-Text → CTA (Link-in-Bio + ManyChat-Keyword) → Hashtag-Trenner (.\n.\n.) → Top 5 Hashtags
- First Comment enthält immer #williwillsversichern + restliche Hashtags

## Gelernte Regeln
- Skaliere Textgrößen so, dass Hauptpunkte die gleiche Breite wie Subheadlines erreichen und untere Textelemente die volle Kastenbreite ausnutzen, um den verfügbaren Raum optimal zu füllen.
- Vergrößere den mittleren Text so weit, dass er die gesamte Slide-Breite von Rand zu Rand ausfüllt.
- Positioniere den Text mit ausreichend Abstand zum unteren Rand, um eine ausgewogene vertikale Zentrierung zu erreichen.
- Verwende konsistente und lesbare Typografie mit ausreichend Kontrast zum Hintergrund.
- Führe A/B-Tests durch, um die Wirksamkeit verschiedener Slide-Varianten zu messen und kontinuierlich zu optimieren.
- Platziere Text im oberen Bereich der Carousel-Slides für bessere Lesbarkeit und Aufmerksamkeit.
- Erstelle für jedes Reel ein neues, aktualisiertes Cover-Design anstatt bestehende zu wiederverwenden.
- Halte Swipe-Hinweise visuell dezent und untergeordnet zum Hauptinhalt.
- Stencil-Headlines (BlackOpsOne 140px) dürfen max 15 Zeichen lang sein, sonst laufen sie aus dem Bild. Bei Reel-Covern: Kurzes Keyword als Stencil, Rest als Sub-Headline.
- ALLE Textelemente müssen max-width haben wenn ein Comic vorhanden ist - auch highlight-box, body-text, subhook. Kein Text darf hinter dem Comic stehen.
