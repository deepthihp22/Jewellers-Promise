import type { Config } from 'tailwindcss';

const config: Config = {
  content: [
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/lib/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        parchment: '#F6F2E9',
        ivory: '#FBF9F4',
        sandstone: '#EDE7DA',
        taupe: '#D8CFC0',
        ink: '#1C1A17',
        charcoal: '#2E2B26',
        muted: '#6E685F',
        antiqueGold: '#9A7B3E',
        champagne: '#C4A86E',
        oxblood: '#6B2737',
        forest: '#2E5A44',
      },
      fontFamily: {
        serif: ['Cormorant Garamond', 'Georgia', 'serif'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['IBM Plex Mono', 'monospace'],
      },
    },
  },
  plugins: [],
};

export default config;
