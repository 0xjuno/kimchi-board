package kimchiboard

import (
	"encoding/base64"
	"strconv"
	"strings"

	"gno.land/p/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchi/v2"
)

// Drawing helpers for the overview. They follow how market data pages lay
// numbers out: a price header with the change next to it and a label and
// value list beside it (as on a coin page), a row of small bars per round
// (as on a status page), and a dense table per coin. Flat, left aligned,
// no decoration; every number comes from a confirmed round. The neutrals
// and the green follow an exchange's public design notes (Kraken's text,
// grey and divider colours, without its brand purple); colour only marks a
// state (up, down, a round's health), numbers use tabular figures.

const (
	inkC   = "#101114"
	bodyC  = "#484b5e"
	muteC  = "#686b82"
	lineC  = "#dedee5"
	upC    = "#149e61"
	downC  = "#d4342c"
	amberC = "#c77700"
	fontSV = `font-family="Inter,'IBM Plex Sans',Helvetica,Arial,sans-serif" style="font-variant-numeric:tabular-nums"`
)

func svgImage(alt, svg string) string {
	return "![" + alt + "](data:image/svg+xml;base64," + base64.StdEncoding.EncodeToString([]byte(svg)) + ")"
}

func text(x, y, size int, weight, color, anchor, s string) string {
	a := ""
	if anchor != "" {
		a = ` text-anchor="` + anchor + `"`
	}
	return `<text x="` + itoa(x) + `" y="` + itoa(y) + `" font-size="` + itoa(size) + `" font-weight="` + weight + `" fill="` + color + `"` + a + `>` + esc(s) + `</text>`
}

// headerSVG is the top of the overview: BTC's premium on Upbit, its change
// since the previous confirmed round, the round's state, the split into the
// dollar and the coin, and the inputs behind it.
func headerSVG(rd, prev *Round, live bool, state string) string {
	const w, h = 900, 210
	total := rd.UpbitPPM[0]
	dollar := rd.USDTPPM
	own, _ := coinPremium(rd, 0, VenueUpbit)
	var b strings.Builder
	b.WriteString(`<svg xmlns="http://www.w3.org/2000/svg" width="900" height="210" viewBox="0 0 900 210" ` + fontSV + `>`)
	// left: the number
	b.WriteString(text(0, 22, 14, "600", inkC, "", "Bitcoin kimchi premium"))
	b.WriteString(text(172, 22, 14, "400", muteC, "", "Upbit against abroad"))
	b.WriteString(text(-3, 84, 56, "600", inkC, "", kimchi.FormatPPM(total)))
	if prev != nil {
		d := total - prev.UpbitPPM[0]
		color := upC
		if d < 0 {
			color = downC
		}
		b.WriteString(text(240, 82, 17, "600", color, "", fmtPts(d)+" pts"))
		b.WriteString(text(330, 82, 14, "400", muteC, "", "since round "+itoa64(prev.ID)))
	}
	dot := upC
	if !live {
		dot = amberC
	}
	b.WriteString(`<circle cx="5" cy="127" r="5" fill="` + dot + `"/>`)
	b.WriteString(text(16, 132, 14, "400", bodyC, "", state))
	// the split bar, thin, like a range bar
	ad, ao := min64(abs64(dollar), 10_000_000), min64(abs64(own), 10_000_000)
	const bw = 400
	b.WriteString(`<rect x="0" y="160" width="400" height="8" fill="` + lineC + `"/>`)
	if (dollar >= 0) == (own >= 0) {
		span := max64(ad+ao, 1)
		dw := int(int64(bw) * ad / span)
		b.WriteString(`<rect x="0" y="160" width="` + itoa(dw) + `" height="8" fill="` + bodyC + `"/>`)
		b.WriteString(`<rect x="` + itoa(dw) + `" y="160" width="` + itoa(bw-dw) + `" height="8" fill="#b9bccb"/>`)
	} else {
		big, small, bigColor := ad, ao, bodyC
		if ao > ad {
			big, small, bigColor = ao, ad, "#b9bccb"
		}
		cw := int(int64(bw) * small / max64(big, 1))
		b.WriteString(`<rect x="0" y="160" width="400" height="8" fill="` + bigColor + `"/>`)
		b.WriteString(`<rect x="` + itoa(bw-cw) + `" y="160" width="` + itoa(cw) + `" height="8" fill="#ffffff" stroke="` + bodyC + `" stroke-width="1" stroke-dasharray="3 2"/>`)
	}
	b.WriteString(text(0, 190, 14, "400", bodyC, "", "the dollar "+kimchi.FormatPPM(dollar)))
	b.WriteString(text(400, 190, 14, "400", bodyC, "end", "the coin "+kimchi.FormatPPM(own)))
	// right: label and value rows
	m := rd.Med[0]
	rows := [][2]string{
		{"BTC on Upbit", kimchi.FormatFixed(m.Upbit, kimchi.KRWScale, 0) + " won"},
		{"BTC abroad (median of 3)", "$" + kimchi.FormatFixed(m.USD, kimchi.USDScale, 2)},
		{"USD/KRW rate (median of 3)", kimchi.FormatFixed(rd.FX, kimchi.FXScale, 2)},
		{"USDT on Upbit", kimchi.FormatFixed(rd.USDT, kimchi.KRWScale, 2) + " won"},
		{"BTC premium on Bithumb", kimchi.FormatPPM(rd.BithumbPPM[0])},
	}
	for i, r := range rows {
		y := 22 + i*44
		b.WriteString(text(480, y, 14, "400", muteC, "", r[0]))
		b.WriteString(text(900, y, 14, "600", inkC, "end", r[1]))
		b.WriteString(`<line x1="480" x2="900" y1="` + itoa(y+16) + `" y2="` + itoa(y+16) + `" stroke="` + lineC + `"/>`)
	}
	b.WriteString(`</svg>`)
	return svgImage("Bitcoin's kimchi premium on Upbit, split into the dollar and the coin", b.String())
}

// healthSVG draws one bar per round for the last n rounds up to now: green
// when three or more reports were used, teal when two agreeing reports
// confirmed it, amber when reports came but did not confirm it, grey when
// no report came.
func healthSVG(now int64, n int) (string, int) {
	const w, h = 900, 64
	thisRound := now / RoundSeconds
	confirmed := 0
	gap := 3
	bwid := (w - gap*(n-1)) / n
	var b strings.Builder
	b.WriteString(`<svg xmlns="http://www.w3.org/2000/svg" width="900" height="64" viewBox="0 0 900 64" ` + fontSV + `>`)
	for k := 0; k < n; k++ {
		id := thisRound - int64(n-1-k)
		color := lineC
		if rd, ok := loadSummary(id); ok {
			switch {
			case rd.Confirmed && rd.NUsed >= 3:
				color = upC
				confirmed++
			case rd.Confirmed:
				color = "#7cc4a1"
				confirmed++
			case id == thisRound:
				color = "#b9bccb" // the round in progress
			default:
				color = amberC
			}
		} else if id == thisRound {
			color = "#b9bccb"
		}
		b.WriteString(`<rect x="` + itoa(k*(bwid+gap)) + `" y="10" width="` + itoa(bwid) + `" height="28" fill="` + color + `"/>`)
	}
	b.WriteString(text(0, 58, 12, "400", muteC, "", itoa(n*int(RoundSeconds)/3600)+" hours ago"))
	b.WriteString(text(900, 58, 12, "400", muteC, "end", "now"))
	b.WriteString(`</svg>`)
	return svgImage("rounds in the last hours", b.String()), confirmed
}

// fmtPts formats a ppm difference as percentage points with two decimals.
func fmtPts(d int64) string {
	return strings.TrimSuffix(kimchi.FormatPPM(d), "%")
}

func itoa64(n int64) string { return strconv.FormatInt(n, 10) }

func abs64(v int64) int64 {
	if v == -9223372036854775808 {
		return 9223372036854775807
	}
	if v < 0 {
		return -v
	}
	return v
}

// esc keeps text safe inside SVG.
func esc(s string) string {
	s = strings.ReplaceAll(s, "&", "&amp;")
	s = strings.ReplaceAll(s, "<", "&lt;")
	return strings.ReplaceAll(s, ">", "&gt;")
}
