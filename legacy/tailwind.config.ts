import type { Config } from 'tailwindcss';
const config: Config = { content: ['./app/**/*.{js,ts,jsx,tsx,mdx}','./components/**/*.{js,ts,jsx,tsx,mdx}'], theme: { extend: { colors: { ink:'#22211F', paper:'#F7F6F2', gold:'#B88A45', lavender:'#A99BCB' }, fontFamily: { sans:['var(--font-inter)','Arial','sans-serif'] } } }, plugins: [] };
export default config;
