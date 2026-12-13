// Package kimchicall is a small game built on Kimchi Board: call whether a
// coin's kimchi premium will be higher or lower three rounds from now. It
// pays points only, no coins.
//
// It is also the reference consumer of the board. It reads confirmed rounds
// through the board's read functions, refuses to open a call on a stale
// board (kimchi.Fresh), and settles a call only after its target round has
// ended, when no later report can change that round any more.
package kimchicall

import (
	"strconv"
	"strings"
	"time"

	"gno.land/p/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchi/v1"
	"gno.land/p/nt/avl/v0"
	"gno.land/p/nt/ufmt/v0"
	board "gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v1"
)

const (
	// Horizon is how many rounds after the current one a call is judged.
	Horizon int64 = 3
	// MaxOpen is how many unsettled calls one address may hold.
	MaxOpen = 3
	// topN is the length of the scoreboard.
	topN = 10
	// listN bounds each list on the page so rendering cost stays flat.
	listN = 20
)

// Call is one prediction.
type Call struct {
	ID          int
	Player      address
	Asset       string
	Venue       string
	Up          bool
	BaseRound   int64
	BasePPM     int64
	TargetRound int64
	Opened      int64
	State       string // "open", "won", "lost", "flat", "void"
	ResultPPM   int64
}

// Player is a scoreboard row.
type Player struct {
	Addr    address
	Points  int
	Calls   int
	OpenIDs []int
	Streak  int
	Best    int
}

var (
	calls   avl.Tree // padded id -> *Call
	players avl.Tree // address -> *Player
	top     []address
	nextID  = 1
	settled int
)

func callKey(id int) string {
	s := strconv.Itoa(id)
	for len(s) < 9 {
		s = "0" + s
	}
	return s
}

func playerOf(a address) *Player {
	if v := players.Get(a.String()); v != nil {
		return v.(*Player)
	}
	p := &Player{Addr: a}
	players.Set(a.String(), p)
	return p
}

func getCall(id int) *Call {
	v := calls.Get(callKey(id))
	if v == nil {
		return nil
	}
	return v.(*Call)
}

// Open places a call that asset's premium on venue ("upbit" or "bithumb")
// will be higher (up) or lower in round current+Horizon than in the newest
// confirmed round. Before it opens, any of the caller's calls whose target
// round has ended are settled. It returns the call id.
func Open(cur realm, asset, venue string, up bool) int {
	if !cur.IsCurrent() {
		panic("spoofed realm")
	}
	who := cur.Previous().Address()
	ppm, round, updated, ok := board.Premium(asset, venue)
	if !ok {
		panic("no confirmed premium for " + asset + " on " + venue)
	}
	now := time.Now().Unix()
	if !kimchi.Fresh(updated, now, board.RoundSeconds) {
		panic("the board has no fresh confirmed round, try later")
	}
	p := playerOf(who)
	settleMatured(p, now)
	if len(p.OpenIDs) >= MaxOpen {
		panic("at most " + strconv.Itoa(MaxOpen) + " open calls; wait for one to end")
	}
	c := &Call{
		ID: nextID, Player: who, Asset: asset, Venue: venue, Up: up,
		BaseRound: round, BasePPM: ppm, TargetRound: now/board.RoundSeconds + Horizon,
		Opened: now, State: "open",
	}
	calls.Set(callKey(c.ID), c)
	nextID++
	p.OpenIDs = append(p.OpenIDs, c.ID)
	p.Calls++
	return c.ID
}

// Settle closes a call once its target round has ended. Anyone can settle
// any call. A target round that ended without reaching the board's quorum,
// or that has left the board's history, voids the call.
func Settle(cur realm, id int) string {
	if !cur.IsCurrent() {
		panic("spoofed realm")
	}
	c := getCall(id)
	if c == nil {
		panic("unknown call")
	}
	if c.State != "open" {
		panic("call already " + c.State)
	}
	now := time.Now().Unix()
	if now < board.RoundTime(c.TargetRound+1) {
		panic("target round " + strconv.FormatInt(c.TargetRound, 10) + " has not ended yet")
	}
	resolve(c, playerOf(c.Player))
	return c.State
}

func settleMatured(p *Player, now int64) {
	ids := append([]int{}, p.OpenIDs...)
	for _, id := range ids {
		c := getCall(id)
		if c != nil && c.State == "open" && now >= board.RoundTime(c.TargetRound+1) {
			resolve(c, p)
		}
	}
}

// resolve judges an open call whose target round has ended.
func resolve(c *Call, p *Player) {
	result, ok := board.PremiumAt(c.Asset, c.Venue, c.TargetRound)
	switch {
	case !ok:
		c.State = "void"
	case result == c.BasePPM:
		c.State = "flat"
	case (result > c.BasePPM) == c.Up:
		c.State = "won"
		p.Points++
		p.Streak++
		if p.Streak > p.Best {
			p.Best = p.Streak
		}
	default:
		c.State = "lost"
		p.Streak = 0
	}
	c.ResultPPM = result
	settled++
	var keep []int
	for _, id := range p.OpenIDs {
		if id != c.ID {
			keep = append(keep, id)
		}
	}
	p.OpenIDs = keep
	if c.State == "won" {
		bumpTop(p)
	}
}

// bumpTop keeps the scoreboard: the topN players by points, ties by who
// got there first.
func bumpTop(p *Player) {
	found := false
	for _, a := range top {
		if a == p.Addr {
			found = true
		}
	}
	if !found {
		top = append(top, p.Addr)
	}
	for i := 1; i < len(top); i++ {
		for j := i; j > 0 && Points(top[j]) > Points(top[j-1]); j-- {
			top[j], top[j-1] = top[j-1], top[j]
		}
	}
	if len(top) > topN {
		top = top[:topN]
	}
}

// Points returns an address's score.
func Points(a address) int {
	if v := players.Get(a.String()); v != nil {
		return v.(*Player).Points
	}
	return 0
}

// State returns a call's state ("open", "won", "lost", "flat", "void"),
// or "" for an unknown id.
func State(id int) string {
	if c := getCall(id); c != nil {
		return c.State
	}
	return ""
}

const (
	boardLink = "/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v1"
	callLink  = "/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchicall/v1"
)

func dir(up bool) string {
	if up {
		return "higher"
	}
	return "lower"
}

// Render shows the latest calls, the scoreboard and links that open a call
// in gnoweb's action form.
func Render(path string) string {
	var b strings.Builder
	b.WriteString("# Kimchi Call\n\n")
	b.WriteString(ufmt.Sprintf("Will the kimchi premium be higher or lower than in the newest confirmed round of [Kimchi Board](%s)? A call is judged on the round %d after the current one (rounds are %d minutes), once that round has ended. Points only, no coins.\n\n",
		boardLink, Horizon, board.RoundSeconds/60))
	if ppm, round, updated, ok := board.Premium("BTC", "upbit"); ok {
		t := time.Unix(updated, 0).UTC().Add(9 * time.Hour).Format("15:04")
		b.WriteString(ufmt.Sprintf("BTC on Upbit as of round %d (%s KST): **%s**.\n\n", round, t, kimchi.FormatPPM(ppm)))
	}
	b.WriteString("Open a call:\n\n")
	for _, sym := range []string{"BTC", "ETH", "XRP", "SOL"} {
		b.WriteString(ufmt.Sprintf("- %s on Upbit: [higher](%s$help&func=Open&asset=%s&venue=upbit&up=true) or [lower](%s$help&func=Open&asset=%s&venue=upbit&up=false)\n",
			sym, callLink, sym, callLink, sym))
	}
	b.WriteString("\nAnyone can settle an ended call with `Settle(id)`; your own ended calls also settle when you open the next one.\n\n")

	var open, done []*Call
	scanned := 0
	calls.ReverseIterate("", "", func(_ string, v any) bool {
		c := v.(*Call)
		if c.State == "open" {
			if len(open) < listN {
				open = append(open, c)
			}
		} else if len(done) < listN {
			done = append(done, c)
		}
		scanned++
		return scanned >= 5*listN || (len(open) >= listN && len(done) >= listN)
	})
	b.WriteString("## Latest open calls\n\n")
	if len(open) == 0 {
		b.WriteString("None.\n\n")
	} else {
		b.WriteString("| Id | Player | Call | From (round) | Judged on round |\n|--:|---|---|---|--:|\n")
		for _, c := range open {
			b.WriteString(ufmt.Sprintf("| %d | %s | %s %s on %s | %s (%d) | %d |\n",
				c.ID, short(c.Player), c.Asset, dir(c.Up), c.Venue, kimchi.FormatPPM(c.BasePPM), c.BaseRound, c.TargetRound))
		}
		b.WriteString("\n")
	}
	b.WriteString(ufmt.Sprintf("## Scoreboard\n\n%d calls, %d settled.\n\n", nextID-1, settled))
	if len(top) == 0 {
		b.WriteString("No points yet.\n\n")
	} else {
		b.WriteString("| Player | Points | Calls | Best streak |\n|---|--:|--:|--:|\n")
		for _, a := range top {
			p := playerOf(a)
			b.WriteString(ufmt.Sprintf("| %s | %d | %d | %d |\n", short(p.Addr), p.Points, p.Calls, p.Best))
		}
		b.WriteString("\n")
	}
	b.WriteString("## Latest results\n\n")
	if len(done) == 0 {
		b.WriteString("None yet.\n")
	} else {
		b.WriteString("| Id | Player | Call | From | To | Result |\n|--:|---|---|--:|--:|---|\n")
		for _, c := range done {
			to := kimchi.FormatPPM(c.ResultPPM)
			if c.State == "void" {
				to = "none"
			}
			b.WriteString(ufmt.Sprintf("| %d | %s | %s %s on %s | %s | %s | %s |\n",
				c.ID, short(c.Player), c.Asset, dir(c.Up), c.Venue,
				kimchi.FormatPPM(c.BasePPM), to, c.State))
		}
	}
	return b.String()
}

func short(a address) string {
	s := a.String()
	if len(s) > 12 {
		return s[:8] + ".." + s[len(s)-4:]
	}
	return s
}
