/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        skyblue: {
          50: '#F0F7FF',   // Ultra-light sky wash
          100: '#E0F2FE',  // Soft sky tint / badge bg
          200: '#BAE6FD',  // Sky border / gentle accent
          300: '#7DD3FC',  // Light sky
          400: '#38BDF8',  // Vibrant sky blue
          500: '#0EA5E9',  // Pure sky blue
          600: '#0284C7',  // Primary accessible brand sky blue (4.6:1 WCAG AA)
          700: '#0369A1',  // Deep sky hover
          800: '#075985',  // Dark sky
          900: '#0C4A6E',  // Deepest sky slate
        },
        eoc: {
          darkest: '#F0F7FF',   // Soft sky-white backdrop
          dark: '#FFFFFF',      // Crisp white surface
          card: '#FFFFFF',      // Pure white cards
          cardHover: '#F8FAFC',
          border: '#D9E8F5',    // Soft sky border
          accent: '#0284C7',    // Primary sky blue
          accentHover: '#0369A1',
          accentLight: '#38BDF8',
          accentSoft: '#E0F2FE',
          emerald: '#16A34A',
          amber: '#D97706',
          crimson: '#DC2626',
          cyan: '#0284C7',
        },
        blueprint: {
          bg: '#FFFFFF',
          card: '#F8FAFC',
          border: '#0F172A',
          line: '#1E293B',
          text: '#0F172A',
          muted: '#64748B',
        }
      },
      fontFamily: {
        sans: ['"Inter"', '"Plus Jakarta Sans"', 'system-ui', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto', '"Helvetica Neue"', 'Arial', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', '"Liberation Mono"', '"Courier New"', 'monospace'],
      }
    },
  },
  plugins: [],
}

