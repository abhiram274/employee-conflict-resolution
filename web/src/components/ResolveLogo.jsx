import React from 'react';

export default function ResolveLogo({ size = 34, showText = true, subtitle = null }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0 drop-shadow-sm"
      >
        <rect x="3" y="3" width="13.5" height="13.5" rx="6.75" fill="#C29DE0" />
        <rect x="19.5" y="3" width="13.5" height="13.5" rx="6.75" fill="#F2B495" />
        <rect x="3" y="19.5" width="13.5" height="13.5" rx="6.75" fill="#F4A3B4" />
        <rect x="19.5" y="19.5" width="13.5" height="13.5" rx="6.75" fill="#8C73B5" />
      </svg>
      {showText && (
        <div className="leading-tight">
          <div className="font-extrabold tracking-tight text-sm sm:text-base text-espresso">
            Employee <span className="text-soft-plum">Conflict Resolution</span>
          </div>
          {subtitle && (
            <div className="text-[10px] font-medium text-espresso-soft truncate max-w-[180px]">
              {subtitle}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
