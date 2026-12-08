"use client";

import { MenuIcon } from "lucide-react";
import { usePathname } from "next/navigation";
import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

/** Below 1024px the Library navigation lives in a drawer. The trigger is touch-sized (44px). */
export function LibraryDrawer({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  // Any move to another page closes it: a link, a new Collection opening, or Back.
  const pathname = usePathname();
  const [at, setAt] = useState(pathname);
  if (pathname !== at) {
    setAt(pathname);
    setOpen(false);
  }

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger
        render={<Button variant="ghost" size="icon-lg" aria-label="Open library" />}
      >
        <MenuIcon aria-hidden="true" />
      </SheetTrigger>
      <SheetContent side="left" className="w-70 max-w-none gap-6 bg-background p-4 pt-5">
        <SheetTitle className="px-2 font-serif text-wordmark">Library</SheetTitle>
        {/* The list scrolls inside the drawer: the page behind it is locked while it is open. */}
        <nav
          aria-label="Library"
          className="-mx-4 -mb-4 flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain px-4 pb-4"
          onClick={(event) => {
            // A link to the page already open changes nothing, so close for it here too; a
            // link opened in a new tab or window leaves this page, and the drawer, as they were.
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            if (event.target instanceof Element && event.target.closest("a[href]")) setOpen(false);
          }}
        >
          {children}
        </nav>
      </SheetContent>
    </Sheet>
  );
}
