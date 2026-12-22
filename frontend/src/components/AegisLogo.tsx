export function AegisLogo({ size = 32 }: { size?: number }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 40 44"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0 drop-shadow-[0_0_10px_rgba(245,184,65,0.35)]"
      >
        <path
          d="M20 2L4 8.5V20.5C4 31.2 10.9 40.3 20 42.8C29.1 40.3 36 31.2 36 20.5V8.5L20 2Z"
          fill="#0b1526"
          stroke="#f5b841"
          strokeWidth="2.5"
        />
        <path
          d="M20 11L12.5 30H16.2L17.8 25.8H22.2L23.8 30H27.5L20 11ZM18.8 22.8L20 19.2L21.2 22.8H18.8Z"
          fill="#f5b841"
        />
      </svg>
      <span className="text-lg font-bold tracking-tight text-white">
        Aegis<span className="text-[#f5b841]">-AI</span>
      </span>
    </div>
  );
}
