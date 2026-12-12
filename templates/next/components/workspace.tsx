import { ArrowLeft, ArrowUpRight, Layers, LockKeyhole } from "lucide-react";
import { cn } from "cn";
import { buttonVariants } from "./ui/button";
import { Card } from "./ui/card";

function Shell({children}: {children: React.ReactNode}) {
  return (
    <div className="min-h-svh bg-[#f7f7fa] text-[#181826]">
      <header className="mx-auto flex h-20 max-w-6xl items-center justify-between px-5 sm:px-10">
        <div className="flex items-center gap-2 text-lg font-semibold tracking-tight">
          <span className="grid size-8 place-items-center rounded-[10px] bg-[#28263b] text-white">
            <Layers size={19} aria-hidden />
          </span>
          Workspace
        </div>
        <span className="flex items-center gap-1.5 text-[13px] text-[#636174]">
          <LockKeyhole size={14} aria-hidden />Private
        </span>
      </header>
      <main className="mx-auto grid min-h-[calc(100svh-5rem)] max-w-5xl items-center px-5 pt-5 pb-20 sm:px-10 sm:pb-28">
        {children}
      </main>
    </div>
  );
}

function Folder() {
  return (
    <svg className="w-64 max-w-full lg:w-80" viewBox="0 0 320 280" fill="none" aria-hidden>
      <defs>
        <linearGradient id="cover" x1="0" x2=".85" y2="1">
          <stop stopColor="#a8a0ff"/><stop offset="1" stopColor="#5640cc"/>
        </linearGradient>
        <linearGradient id="paper" x2="0" y2="1">
          <stop stopColor="white"/><stop offset="1" stopColor="#d9d6fa"/>
        </linearGradient>
      </defs>
      <g transform="rotate(-6 160 144)">
        <path fill="#4932b6" d="M46 78Q46 65 59 65H117L142 87H256Q271 87 271 102V213Q271 228 256 228H61Q46 228 46 213Z"/>
        <rect x="84" y="47" width="148" height="154" rx="9" fill="#c5c0f8" transform="rotate(-9 158 124)"/>
        <g transform="rotate(13 162 130)">
          <rect x="91" y="38" width="152" height="169" rx="9" fill="url(#paper)"/>
          <rect x="108" y="57" width="24" height="23" rx="5" fill="#ffc568"/>
          <path stroke="#c2bfe1" strokeWidth="5" strokeLinecap="round" d="M146 62H213M146 74H183M110 100H222M110 114H208"/>
        </g>
        <path d="M42 132Q40 118 56 118H135Q145 118 152 111L162 102Q168 96 178 96H272Q286 96 284 110L271 216Q269 231 254 231H65Q51 231 50 216Z" fill="url(#cover)" stroke="#bcb1ff" strokeWidth="1.5"/>
        <path d="M76 204H116M76 194H103" stroke="white" opacity=".66" strokeWidth="4" strokeLinecap="round"/>
      </g>
    </svg>
  );
}

const action = cn(buttonVariants(), "h-12 gap-3 px-6 text-[15px] focus-visible:ring-indigo-400");

export function Home() {
  return (
    <Shell>
      <Card className="grid gap-0 rounded-3xl py-0 shadow-xl shadow-[#241655]/5 md:grid-cols-2">
        <div className="grid min-h-56 place-items-center bg-[#e9e7fa] md:order-last md:min-h-[420px]">
          <Folder />
        </div>
        <div className="flex flex-col items-start justify-center p-7 sm:p-12">
          <h1 className="text-4xl font-semibold tracking-[-.05em] md:text-4xl lg:text-5xl">Your documents</h1>
          <p className="mt-4 mb-7 max-w-xs text-base leading-relaxed text-[#626175]">
            Sign in with Google to upload files and access them across your devices.
          </p>
          <a href="/account/" className={action}>
            Open documents <ArrowUpRight aria-hidden />
          </a>
        </div>
      </Card>
    </Shell>
  );
}

export function Account() {
  return (
    <Shell>
      <Card className="mx-auto w-full max-w-xl gap-5 rounded-3xl p-7 sm:p-10">
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- Also rendered as HTML without a Next router. */}
        <a href="/" className="flex min-h-11 w-fit items-center gap-2 text-sm text-[#4935c6] hover:underline">
          <ArrowLeft size={16} aria-hidden /> Back to product
        </a>
        <h1 className="text-3xl font-semibold tracking-tight">Your documents</h1>
        <p id="status" role="status" className="text-base wrap-anywhere text-muted-foreground">Checking your session…</p>
        <button id="login" hidden className={action}>Sign in with Google</button>
        <section id="signed" hidden>
          <form id="upload" className="flex flex-wrap items-center gap-3">
            <input type="file" required aria-label="Choose a file" className="min-w-0 flex-1 file:mr-2 file:min-h-11 file:rounded-lg file:bg-muted file:px-3"/>
            <button className={action}>Upload</button>
          </form>
          <h2 className="mt-6 text-lg font-medium">Private files</h2>
          <ul id="files" className="divide-y [&_button]:min-h-11 [&_button]:text-left [&_button]:wrap-anywhere [&_button]:text-[#4935c6] [&_button]:hover:underline"/>
          <button id="logout" className={cn(buttonVariants({variant:"outline"}), "mt-5 h-11")}>Sign out</button>
        </section>
      </Card>
    </Shell>
  );
}
