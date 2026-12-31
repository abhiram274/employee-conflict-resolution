import React from 'react';
import ResolveLogo from './ResolveLogo';
import {
  ArrowRight,
  Play,
  Zap,
  ShieldCheck,
  BarChart3,
  Lock,
  MessageSquare,
  Search,
  CheckCircle2,
  TrendingUp,
  Send,
  Users,
  Sparkles,
  FileText,
  Settings,
  LayoutDashboard,
  Clock
} from 'lucide-react';

const FEATURES = [
  {
    icon: Zap,
    title: 'Smart Analysis with AI',
    desc: 'Understand conflicts with deep, policy-grounded multi-agent insights.',
    iconWrap: 'bg-pastel-lavender text-[#7C53D1] border-lavender-accent/40',
    cardTone: 'bg-cream-light/95'
  },
  {
    icon: ShieldCheck,
    title: 'HR Approval Workflow',
    desc: 'Ensure fair, human-verified resolutions enforced at the database layer.',
    iconWrap: 'bg-sage-light text-sage-deep border-muted-sage/70',
    cardTone: 'bg-cream-light/95'
  },
  {
    icon: BarChart3,
    title: 'Real-Time Insights',
    desc: 'Track trends, hotspots, and SLA compliance to improve workplace culture.',
    iconWrap: 'bg-soft-peach text-[#D07A55] border-peach-accent/50',
    cardTone: 'bg-cream-light/95'
  },
  {
    icon: Lock,
    title: 'Secure & Private',
    desc: 'Private per-user chat history, tenant isolation, and PII-redacted analytics.',
    iconWrap: 'bg-[#E6ECFB] text-[#5B75C7] border-[#C5D2F3]',
    cardTone: 'bg-cream-light/95'
  }
];

const STEPS = [
  {
    num: '1',
    icon: MessageSquare,
    title: 'Submit a Concern',
    desc: 'Report a conflict privately in just a few clicks.',
    tone: 'bg-lavender-light text-[#7C53D1]'
  },
  {
    num: '2',
    icon: Search,
    title: 'AI Analysis',
    desc: 'Four LangGraph agents review facts & policies.',
    tone: 'bg-[#E9F0FC] text-[#5674C4]'
  },
  {
    num: '3',
    icon: CheckCircle2,
    title: 'Get Resolution',
    desc: 'Receive a fair, human-approved HR decision.',
    tone: 'bg-sage-light text-sage-deep'
  },
  {
    num: '4',
    icon: TrendingUp,
    title: 'Track Progress',
    desc: 'Monitor your ticket and timeline anytime.',
    tone: 'bg-peach-light text-[#CC7A56]'
  }
];

export default function LandingPage({
  currentUser,
  onLogin,
  onRegister,
  onOpenDashboard
}) {
  const scrollTo = (id) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <div id="home" className="min-h-screen bg-warm-cream text-espresso overflow-x-clip">
      {/* 1. STICKY TOP NAVIGATION BAR (Login & Register ALWAYS visible on desktop + mobile) */}
      <header className="sticky top-0 z-50 bg-warm-cream/85 backdrop-blur-md border-b border-cream-dark/70">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => scrollTo('home')}
            className="shrink-0 focus:outline-none"
          >
            <ResolveLogo size={32} />
          </button>

          <nav className="hidden md:flex items-center gap-7 text-sm font-semibold text-espresso-soft">
            <button
              type="button"
              onClick={() => scrollTo('home')}
              className="hover:text-espresso transition-colors"
            >
              Home
            </button>
            <button
              type="button"
              onClick={() => scrollTo('features')}
              className="hover:text-espresso transition-colors"
            >
              Features
            </button>
            <button
              type="button"
              onClick={() => scrollTo('how-it-works')}
              className="hover:text-espresso transition-colors"
            >
              About
            </button>
            <button
              type="button"
              onClick={onOpenDashboard}
              className="hover:text-espresso transition-colors"
            >
              Dashboard
            </button>
          </nav>

          <div className="flex items-center gap-2 sm:gap-4 shrink-0">
            <button
              type="button"
              onClick={onLogin}
              className="text-xs sm:text-sm font-bold text-espresso hover:text-[#7C53D1] transition-colors px-2 py-1.5"
            >
              {currentUser ? 'Switch User' : 'Login'}
            </button>
            <button
              type="button"
              onClick={currentUser ? onOpenDashboard : onRegister}
              className="px-4 sm:px-5 py-2 rounded-full bg-gradient-to-r from-[#8A63E2] to-[#7448D6] hover:from-[#7A53D6] hover:to-[#663BC9] text-white text-xs sm:text-sm font-bold shadow-[0_8px_20px_-6px_rgba(124,83,209,0.55)] transition-all hover:-translate-y-0.5"
            >
              {currentUser ? 'Dashboard' : 'Register'}
            </button>
          </div>
        </div>
      </header>

      {/* 2. HERO SECTION */}
      <section className="relative warm-hero-surface border-b border-cream-dark/50 overflow-hidden">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 pt-12 pb-16 sm:pt-16 sm:pb-24 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          {/* Left Copy */}
          <div className="lg:col-span-6 space-y-6 animate-fadeIn">
            <h1 className="text-4xl sm:text-5xl lg:text-[3.6rem] font-extrabold tracking-tight text-espresso leading-[1.08]">
              Resolve Conflicts,
              <br />
              Build a Better
              <br />
              <span className="text-transparent bg-clip-text bg-gradient-to-r from-[#8A63E2] via-[#7A53D6] to-[#B689EC]">
                Workplace
              </span>
            </h1>

            <p className="text-sm sm:text-base text-espresso-soft max-w-lg leading-relaxed">
              An intelligent, empathetic HR assistant to detect, analyze, and resolve employee conflicts with policy-grounded AI and human-approved fairness.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                onClick={onRegister}
                className="px-6 py-3 rounded-full bg-gradient-to-r from-[#8A63E2] to-[#7448D6] hover:from-[#7A53D6] hover:to-[#663BC9] text-white text-sm font-bold shadow-[0_12px_26px_-8px_rgba(124,83,209,0.55)] transition-all hover:-translate-y-0.5 inline-flex items-center gap-2"
              >
                <span>Get Started</span>
                <ArrowRight className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => scrollTo('how-it-works')}
                className="px-6 py-3 rounded-full bg-cream-light/90 hover:bg-cream-light border border-cream-dark text-espresso text-sm font-bold shadow-soft-card transition-all inline-flex items-center gap-2"
              >
                <span>Learn More</span>
                <Play className="w-3.5 h-3.5 text-[#7C53D1] fill-[#7C53D1]" />
              </button>
            </div>
          </div>

          {/* Right Animated 3D AI Letters + Curved Orbital Path */}
          <div className="lg:col-span-6 relative h-[300px] sm:h-[380px] flex items-center justify-center select-none">
            {/* Soft Ambient Halo */}
            <div className="absolute w-72 h-72 sm:w-96 sm:h-96 rounded-full bg-gradient-to-br from-pastel-lavender/80 via-peach-light/60 to-transparent blur-2xl" />

            {/* Curved Orbital Ring SVG */}
            <svg
              viewBox="0 0 500 320"
              className="absolute inset-0 w-full h-full animate-orbit-pulse pointer-events-none"
              fill="none"
            >
              <defs>
                <linearGradient id="orbitGrad" x1="0%" y1="100%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#F5B496" stopOpacity="0.85" />
                  <stop offset="50%" stopColor="#D7B8F3" stopOpacity="0.95" />
                  <stop offset="100%" stopColor="#F2B495" stopOpacity="0.45" />
                </linearGradient>
              </defs>
              <ellipse
                cx="255"
                cy="168"
                rx="208"
                ry="68"
                stroke="url(#orbitGrad)"
                strokeWidth="7"
              />
            </svg>

            {/* 3D AI Letters */}
            <div className="relative z-10 animate-float-slow">
              <div className="text-[7.5rem] sm:text-[10.5rem] font-black tracking-tighter leading-none ai-3d-text transform -skew-x-6 -rotate-6">
                AI
              </div>
            </div>

            {/* Floating Soft Glass Icon Orbs */}
            <div className="absolute top-6 left-10 sm:left-20 w-12 h-12 sm:w-14 sm:h-14 rounded-full bg-cream-light/90 border border-pastel-lavender shadow-soft flex items-center justify-center animate-float-reverse">
              <Users className="w-5 h-5 sm:w-6 sm:h-6 text-[#7C53D1]" />
            </div>

            <div className="absolute bottom-14 left-4 sm:left-10 w-12 h-12 sm:w-14 sm:h-14 rounded-full bg-cream-light/90 border border-muted-sage shadow-soft flex items-center justify-center animate-float-slow">
              <ShieldCheck className="w-5 h-5 sm:w-6 sm:h-6 text-sage-deep" />
            </div>

            <div className="absolute bottom-8 right-6 sm:right-14 w-12 h-12 sm:w-14 sm:h-14 rounded-full bg-cream-light/90 border border-soft-peach shadow-soft flex items-center justify-center animate-float-reverse">
              <BarChart3 className="w-5 h-5 sm:w-6 sm:h-6 text-[#7C53D1]" />
            </div>
          </div>
        </div>
      </section>

      {/* 3. FEATURES SECTION */}
      <section id="features" className="py-16 sm:py-24 max-w-7xl mx-auto px-4 sm:px-6">
        <div className="text-center max-w-2xl mx-auto mb-12 space-y-3">
          <span className="inline-block px-3.5 py-1 rounded-full bg-pastel-lavender/80 border border-lavender-accent/40 text-xs font-bold text-soft-plum">
            Powerful Features
          </span>
          <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-espresso leading-tight">
            Everything you need for
            <br />a{' '}
            <span className="text-[#7C53D1]">harmonious</span> workplace
          </h2>
          <p className="text-sm text-espresso-soft">
            From conflict detection to human-gated resolution, Employee Conflict Resolution empowers HR teams with intelligent tools and privacy-safe insights.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {FEATURES.map((feat) => {
            const Icon = feat.icon;
            return (
              <div
                key={feat.title}
                className={`${feat.cardTone} rounded-3xl p-6 border border-cream-dark/80 shadow-soft-card hover:shadow-soft-lg hover:-translate-y-1 transition-all text-center flex flex-col items-center`}
              >
                <div className={`w-14 h-14 rounded-2xl border flex items-center justify-center mb-4 shadow-sm ${feat.iconWrap}`}>
                  <Icon className="w-6 h-6" />
                </div>
                <h3 className="text-sm font-extrabold text-espresso mb-2">{feat.title}</h3>
                <p className="text-xs text-espresso-soft leading-relaxed">{feat.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* 4. HOW IT WORKS (4-STEP PROCESS) */}
      <section id="how-it-works" className="relative py-16 sm:py-24 bg-gradient-to-br from-cream-light/85 via-peach-light/45 to-lavender-light/55 border-y border-cream-dark/60 overflow-hidden">
        {/* Subtle Gliding Paper Plane Accent */}
        <div className="hidden md:flex absolute top-14 left-12 w-12 h-12 rounded-2xl bg-pastel-lavender/80 border border-lavender-accent/40 items-center justify-center shadow-soft animate-plane-glide pointer-events-none">
          <Send className="w-5 h-5 text-[#7C53D1]" />
        </div>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 relative z-10">
          <div className="text-center max-w-2xl mx-auto mb-12 space-y-3">
            <span className="inline-block px-3.5 py-1 rounded-full bg-pastel-lavender/85 border border-lavender-accent/40 text-xs font-bold text-soft-plum">
              How It Works
            </span>
            <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-espresso">
              A Simple <span className="text-[#7C53D1]">4-Step</span> Process
            </h2>
            <p className="text-sm text-espresso-soft">
              From a raised concern to a resolved solution — in just a few calm, transparent steps.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {STEPS.map((step, idx) => {
              const Icon = step.icon;
              return (
                <div key={step.num} className="relative flex flex-col items-center">
                  <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[#9D79EA] to-[#7448D6] text-white font-extrabold text-xs flex items-center justify-center shadow-soft mb-[-14px] z-10">
                    {step.num}
                  </div>
                  <div className="w-full h-full bg-cream-light/95 rounded-3xl p-6 pt-8 border border-cream-dark/80 shadow-soft-card hover:shadow-soft hover:-translate-y-1 transition-all text-center flex flex-col items-center">
                    <div className={`w-12 h-12 rounded-2xl flex items-center justify-center mb-3 ${step.tone}`}>
                      <Icon className="w-5 h-5" />
                    </div>
                    <h3 className="text-sm font-extrabold text-espresso mb-1.5">{step.title}</h3>
                    <p className="text-xs text-espresso-soft leading-relaxed">{step.desc}</p>
                  </div>
                  {idx < STEPS.length - 1 && (
                    <ArrowRight className="hidden lg:block w-4 h-4 text-soft-plum/50 absolute -right-3.5 top-1/2 translate-y-1" />
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 5. DASHBOARD PREVIEW SECTION */}
      <section className="py-16 sm:py-24 max-w-7xl mx-auto px-4 sm:px-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          {/* Left Text */}
          <div className="lg:col-span-4 space-y-5">
            <span className="inline-block px-3.5 py-1 rounded-full bg-pastel-lavender/80 border border-lavender-accent/40 text-xs font-bold text-soft-plum">
              Dashboard Preview
            </span>
            <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-espresso leading-[1.12]">
              Track. Analyze.
              <br />
              Resolve.
            </h2>
            <p className="text-sm text-espresso-soft leading-relaxed">
              Get real-time insights, monitor conflict trends, enforce SLA deadlines, and take action with confidence.
            </p>
            <button
              type="button"
              onClick={onOpenDashboard}
              className="px-6 py-3 rounded-full bg-gradient-to-r from-[#8A63E2] to-[#7448D6] hover:from-[#7A53D6] hover:to-[#663BC9] text-white text-sm font-bold shadow-[0_12px_26px_-8px_rgba(124,83,209,0.55)] transition-all hover:-translate-y-0.5 inline-flex items-center gap-2"
            >
              <span>Explore Dashboard</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {/* Right Realistic App Mockup Frame */}
          <div className="lg:col-span-8 relative">
            <div className="soft-card rounded-3xl p-4 sm:p-5 shadow-soft-lg border border-cream-dark">
              <div className="grid grid-cols-12 gap-4">
                {/* Mock Sidebar */}
                <div className="hidden sm:flex sm:col-span-3 flex-col gap-2 bg-warm-cream/75 rounded-2xl p-3 border border-cream-dark/60">
                  <div className="mb-2">
                    <ResolveLogo size={22} showText={true} />
                  </div>
                  {[
                    { label: 'Dashboard', icon: LayoutDashboard, active: true },
                    { label: 'Tickets', icon: FileText },
                    { label: 'Analytics', icon: BarChart3 },
                    { label: 'Policies', icon: ShieldCheck },
                    { label: 'Settings', icon: Settings }
                  ].map((item) => {
                    const Icon = item.icon;
                    return (
                      <div
                        key={item.label}
                        className={`flex items-center gap-2 px-2.5 py-2 rounded-xl text-[11px] font-semibold ${
                          item.active
                            ? 'bg-pastel-lavender/80 text-soft-plum'
                            : 'text-espresso-soft'
                        }`}
                      >
                        <Icon className="w-3.5 h-3.5" />
                        <span>{item.label}</span>
                      </div>
                    );
                  })}
                </div>

                {/* Mock Main Panel */}
                <div className="col-span-12 sm:col-span-9 space-y-4">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-extrabold text-espresso">Dashboard Overview</span>
                    <span className="text-[10px] font-semibold px-2.5 py-1 rounded-full bg-sage-light text-sage-deep border border-muted-sage/70">
                      PII-Redacted Live Data
                    </span>
                  </div>

                  {/* Mini KPI Row */}
                  <div className="grid grid-cols-3 gap-3">
                    <div className="rounded-2xl p-3 bg-lavender-light/70 border border-pastel-lavender">
                      <div className="text-lg sm:text-xl font-extrabold text-espresso">24</div>
                      <div className="text-[10px] text-espresso-soft font-semibold">Total Tickets</div>
                    </div>
                    <div className="rounded-2xl p-3 bg-sage-light/70 border border-muted-sage/70">
                      <div className="text-lg sm:text-xl font-extrabold text-espresso">18</div>
                      <div className="text-[10px] text-espresso-soft font-semibold">Resolved</div>
                    </div>
                    <div className="rounded-2xl p-3 bg-peach-light/70 border border-soft-peach">
                      <div className="text-lg sm:text-xl font-extrabold text-espresso">6</div>
                      <div className="text-[10px] text-espresso-soft font-semibold">Pending</div>
                    </div>
                  </div>

                  {/* Mini Charts Row */}
                  <div className="grid grid-cols-12 gap-3">
                    <div className="col-span-12 sm:col-span-7 rounded-2xl p-3 bg-warm-cream/65 border border-cream-dark/60">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-[11px] font-bold text-espresso">Resolution Trends</span>
                        <span className="text-[9px] text-espresso-soft">Last 30 days</span>
                      </div>
                      <svg viewBox="0 0 260 72" className="w-full h-16">
                        <defs>
                          <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor="#9B7BE6" stopOpacity="0.35" />
                            <stop offset="100%" stopColor="#9B7BE6" stopOpacity="0.02" />
                          </linearGradient>
                        </defs>
                        <path
                          d="M0,58 C35,50 60,42 92,46 C126,50 155,28 190,26 C220,24 238,14 260,10 L260,72 L0,72 Z"
                          fill="url(#trendFill)"
                        />
                        <path
                          d="M0,58 C35,50 60,42 92,46 C126,50 155,28 190,26 C220,24 238,14 260,10"
                          fill="none"
                          stroke="#7C53D1"
                          strokeWidth="2.5"
                          strokeLinecap="round"
                        />
                      </svg>
                    </div>

                    <div className="col-span-12 sm:col-span-5 rounded-2xl p-3 bg-warm-cream/65 border border-cream-dark/60 flex items-center gap-3">
                      <div className="w-16 h-16 rounded-full shrink-0 border-[10px] border-[#8A63E2] border-t-[#E4A88B] border-r-[#B9CBB9]" />
                      <div className="space-y-1 text-[10px] font-semibold text-espresso-soft">
                        <div className="font-bold text-espresso text-[11px]">By Category</div>
                        <div className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-[#8A63E2]" />Policy</div>
                        <div className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-[#E4A88B]" />Behavior</div>
                        <div className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-[#B9CBB9]" />Workload</div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Floating +24% Badge */}
            <div className="hidden sm:flex flex-col absolute -top-4 -right-4 rounded-2xl bg-cream-light border border-cream-dark shadow-soft-lg px-4 py-2.5 animate-float-slow">
              <span className="text-sm font-extrabold text-sage-deep inline-flex items-center gap-1">
                <TrendingUp className="w-3.5 h-3.5" /> +24%
              </span>
              <span className="text-[10px] text-espresso-soft font-semibold">Resolution Rate</span>
            </div>
          </div>
        </div>
      </section>

      {/* 6. FINAL CTA SECTION WITH HUMAN-CENTERED CARD ILLUSTRATION */}
      <section className="py-16 sm:py-24 max-w-7xl mx-auto px-4 sm:px-6">
        <div className="warm-hero-surface rounded-[2rem] p-8 sm:p-12 border border-cream-dark/80 shadow-soft-lg grid grid-cols-1 lg:grid-cols-12 gap-8 items-center overflow-hidden">
          <div className="lg:col-span-6 space-y-5">
            <span className="inline-block px-3.5 py-1 rounded-full bg-cream-light/90 border border-cream-dark text-xs font-bold text-soft-plum">
              Get Started Today
            </span>
            <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-espresso leading-tight">
              Ready to build a peaceful workplace?
            </h2>
            <p className="text-sm text-espresso-soft max-w-md leading-relaxed">
              Join HR teams using Employee Conflict Resolution for smarter, faster, and fairer conflict resolution — with full privacy and human approval at every step.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onRegister}
                className="px-6 py-3 rounded-full bg-gradient-to-r from-[#8A63E2] to-[#7448D6] hover:from-[#7A53D6] hover:to-[#663BC9] text-white text-sm font-bold shadow-[0_12px_26px_-8px_rgba(124,83,209,0.55)] transition-all hover:-translate-y-0.5 inline-flex items-center gap-2"
              >
                <span>Sign Up</span>
                <ArrowRight className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={onLogin}
                className="px-6 py-3 rounded-full bg-cream-light hover:bg-white border border-cream-dark text-espresso text-sm font-bold transition-all"
              >
                Sign In
              </button>
            </div>
          </div>

          {/* Human-Centered Team Collaboration Illustration (Pure CSS/React/SVG) */}
          <div className="lg:col-span-6 flex items-center justify-center">
            <div className="relative w-full max-w-md bg-cream-light/85 rounded-3xl p-6 border border-cream-dark shadow-soft space-y-4">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-soft-plum">
                  <Sparkles className="w-4 h-4 text-peach-accent" />
                  Collaborative HR &amp; Team Review
                </span>
                <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-sage-light text-sage-deep">
                  Human-Gated
                </span>
              </div>

              <div className="grid grid-cols-3 gap-3">
                {[
                  { name: 'Employee', role: 'Private Intake', bg: 'bg-pastel-lavender/70', icon: MessageSquare, iconColor: 'text-[#7C53D1]' },
                  { name: 'AI Agents', role: 'Policy Grounded', bg: 'bg-peach-light/80', icon: Sparkles, iconColor: 'text-[#D07A55]' },
                  { name: 'HR Team', role: 'Final Approval', bg: 'bg-sage-light/80', icon: ShieldCheck, iconColor: 'text-sage-deep' }
                ].map((node) => {
                  const Icon = node.icon;
                  return (
                    <div key={node.name} className={`rounded-2xl p-3.5 text-center border border-cream-dark/50 ${node.bg}`}>
                      <Icon className={`w-6 h-6 mx-auto mb-2 ${node.iconColor}`} />
                      <div className="text-xs font-extrabold text-espresso">{node.name}</div>
                      <div className="text-[10px] text-espresso-soft mt-0.5">{node.role}</div>
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center justify-between rounded-2xl bg-warm-cream/80 px-4 py-2.5 border border-cream-dark/60 text-xs">
                <span className="flex items-center gap-2 font-semibold text-espresso">
                  <Clock className="w-4 h-4 text-soft-plum" />
                  SLA-Protected &amp; Audited
                </span>
                <CheckCircle2 className="w-4 h-4 text-sage-deep" />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* COMPLETE FOOTER */}
      <footer className="border-t border-cream-dark/70 bg-cream-light/70">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex flex-wrap items-center justify-center sm:justify-start gap-6">
            <ResolveLogo size={28} />
            <div className="flex items-center gap-5 text-xs font-semibold text-espresso-soft">
              <button type="button" onClick={() => scrollTo('home')} className="hover:text-espresso">Home</button>
              <button type="button" onClick={() => scrollTo('features')} className="hover:text-espresso">Features</button>
              <button type="button" onClick={() => scrollTo('how-it-works')} className="hover:text-espresso">About</button>
              <button type="button" onClick={onOpenDashboard} className="hover:text-espresso">Dashboard</button>
            </div>
          </div>

          <div className="text-xs font-medium text-espresso-soft">
            &copy; {new Date().getFullYear()} Employee Conflict Resolution &middot; Smarter HR. Happier Workplace.
          </div>
        </div>
      </footer>
    </div>
  );
}
