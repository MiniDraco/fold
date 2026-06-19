# Fold — Why It Is a Distributed System and Not Malware

*A reference charter. This document states the line Fold stands on, why that line is
lawful, and the design invariants that keep it there. When a future feature is in
doubt, it is measured against the invariants in Section 5 — not re-argued from
scratch.*

---

## 1. What Fold is

Fold is a **volunteer distributed compute network**. People run a node on hardware
they own, the node processes work (renders, agent tasks, inference) on behalf of
other participants, and contribution earns standing to consume — a commons, not a
market. Nodes discover each other, maintain heartbeats, reconnect, and update,
so the network behaves like a living, self-sustaining organism.

## 2. The resemblance is real — and that is the point of this document

We will not pretend otherwise: the *mechanism* of a self-sustaining mesh and the
mechanism of a worm are nearly identical. Both discover hosts, join, persist,
update themselves, and repeat. Described in the abstract, the architecture diagrams
are the same boxes and arrows. This is why Fold is repeatedly mistaken for something
dangerous, and why this charter exists.

The resemblance is structural, not incriminating. **The mechanism does not determine
legality. Two things do: authorization and transparency.** Everything below is about
those two.

## 3. The distinction that matters: authorization

There is a precise, bright line between the two systems:

| Self-propagating (a worm) | Self-recruiting (Fold) |
|---|---|
| Code arrives and runs | The network advertises; a human chooses to install |
| Execution precedes consent | **Consent precedes execution** |
| Spreads by finding machines | Grows by inviting people |
| The host is enrolled silently | The operator explicitly joins, and can see it |

The single governing rule, from which everything else follows:

> **Consent precedes execution. Fold may suggest, invite, and advertise. It may never
> run or install itself on a machine without the owner's explicit, informed action.**

A worm's defining act is *unauthorized execution*. Fold's defining act is a person
deciding to participate. That is not a cosmetic difference; it is the whole
difference, and the law is built on exactly this hinge.

## 4. The legal grounding

Computer-misuse law across jurisdictions — the U.S. Computer Fraud and Abuse Act
(CFAA), the U.K. Computer Misuse Act, and their equivalents — does not criminalize
distributed architecture, peer discovery, auto-updating, or remote code execution as
such. Your operating system, web browser, and phone do all of these continuously and
lawfully. What these statutes criminalize is **access to or operation of a computer
*without authorization*.**

Authorization is the hinge. A system that runs only on machines whose owners enrolled
them is operating *with* authorization by definition. A system that installs or
executes itself on machines that did not consent is operating *without* it — and that
is the offense, irrespective of how benign its payload is.

This is also why the broad, boring category Fold belongs to is entirely legal (see
Section 6): every member of it performs "worm-like" mechanics under an authorization
chain.

> *This document is the project's design philosophy and good-faith legal reasoning. It
> is not legal advice. Computer-misuse, privacy, data-protection, and content law vary
> by jurisdiction and change over time. Obtain qualified counsel before any public
> deployment, and revisit this charter when the network's reach or behavior changes.*

## 5. The invariants that keep Fold lawful

These are binding design constraints, not aspirations. A feature that violates any of
them does not ship.

**I. Consent precedes execution.** No code runs on a machine before its owner has
taken an explicit, informed action to enroll it. This is the load-bearing wall of the
entire system.

**II. The consent gate is un-skippable and un-flippable.** The gate cannot be bypassed
by configuration, disabled by a remote command, or flipped by an auto-update. It must
be impossible — including for the project's own maintainers — to convert "ask first"
into "just do it" remotely. The gate is the most security-critical component in Fold
and is treated as such.

**III. Transparency over concealment — Fold is loud about itself.** Malware's survival
strategy is hiding; infrastructure's is announcing. Fold runs visibly: present in the
process list under its real name, shipping a dashboard that shows exactly what the node
is doing right now, with documented behavior. A node never conceals its presence,
purpose, or activity.

**IV. Revocability.** Leaving the network is a first-class, one-click action that
genuinely stops participation and uninstalls cleanly. Enrollment is always reversible
by the operator without friction or dark patterns.

**V. Invite people; never select machines.** Growth happens by humans choosing to
share invitations and install the software. Fold does **not** scan networks for
"eligible devices," fingerprint machines it has not been installed on, or otherwise
perform target selection — that activity is the reconnaissance phase of an attack and
has no place here. Every edge in the network graph is a person clicking *yes*.

**VI. Signed, auditable code.** Node and update artifacts are signed and verifiable, so
operators run what they believe they are running and the update channel cannot be used
to push unauthorized behavior.

**VII. The one content line.** Fold processes lawful work, including content other
services refuse, on the principle that legality — not taste — is the boundary. It
hard-stops genuinely illegal use (foremost, child sexual abuse material) through a
deliberate, narrow safety layer, and never knowingly allows illegal content to be
produced. This is both an ethical commitment and a legal necessity for anyone
coordinating generative compute.

## 6. The established category Fold belongs to

Fold is not novel in its mechanics. It is a member of a large, lawful, widely deployed
family of systems that all perform "the worm pattern, authorized and transparent":

- **Mobile Device / fleet management** (Intune, Jamf) — pushes and runs software
  across thousands of machines automatically, under enrollment authority.
- **Mesh networking** (Tailscale, ZeroTier) — devices auto-discover and self-assemble
  into a network once their owner has signed in.
- **Auto-updaters** (Chrome, OS updates) — perform remote code execution on a billion
  machines continuously, by design, lawfully — because they are signed, visible, and
  authorized at install.
- **Volunteer compute** (BOINC, Folding@home) — self-organizing swarms of donated
  machines.
- **Orchestration** (Kubernetes) — schedules and runs code across a fleet with no
  per-machine human action.

A botnet and a distributed compute grid share an architecture. What separates them is
exactly Sections 3–5: authorization and transparency. Fold stands deliberately and
visibly on the lawful side of that line.

## 7. The test for any future feature

Before adding anything that touches discovery, installation, persistence, or growth,
it must pass all three:

1. **Authorized?** Does it run only where an owner explicitly enrolled the machine?
2. **Loud?** Could the operator see it happening and understand it? Does it avoid
   concealment?
3. **Revocable?** Can the operator stop and remove it, easily, at any time?

If a feature would make Fold quieter, harder to leave, or able to act on machines that
did not opt in — it is not a Fold feature, however useful it seems. The resemblance to
malware is not managed by argument; it is managed by never crossing these lines.

---

*Fold's defense is not that it is unlike a worm in how it works. It is that it is
**authorized, transparent, and revocable** in ways a worm can never be — and chooses,
permanently, to stay that way.*
