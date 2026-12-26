# Web front end

Next.js (App Router), TypeScript and Tailwind CSS.

```bash
npm install
npm run dev      # http://localhost:3000
npm run lint
npm run build
```

The chat gives a placeholder reply. To connect the real agent, replace
`getReply` in `lib/chat.ts`.

Colours live in `app/themes.css`, one block per theme. Set `THEME` in
`app/layout.tsx` to choose one.

On Vercel, set the project's root directory to `web`.
