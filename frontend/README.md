# Front end

React, TypeScript and Vite. The backend must run on port 9000. Node 22 or newer.

```
npm install
npm run dev      # http://localhost:5173
npm run build    # writes dist/, which the backend and Vercel serve
npm run lint
```

| Folder | What is in it |
|---|---|
| `src/lib` | The API client, the sign-in session, the 3-second refresh, and how values are written |
| `src/pages` | One file for each page |
| `src/components` | Pieces that pages share, such as the money map and the decision receipts |
| `src/styles` | `tokens.css` holds the theme. Change colours and fonts there |

All access rules are checked by the backend. The front end only shows what it receives.
