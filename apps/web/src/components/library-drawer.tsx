"use client";

import { MenuIcon } from "lucide-react";
import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

/** Below 1024px the Library navigation lives in a drawer. The trigger is touch-sized (44px). */
export function LibraryDrawer({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);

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
            // A link opens its page in place, so the drawer would stay on top of it.
            if (event.target instanceof Element && event.target.closest("a[href]")) setOpen(false);
          }}
        >
          {children}
        </nav>
      </SheetContent>
    </Sheet>
  );
}
