"use client";

import { createContext } from "react";

/**
 * How many Documents the Collection on this page has now, as the Library shows them (#173):
 * its controls, made on the server when the page loaded, read the count as it is when used.
 */
export const DocumentCount = createContext<number | null>(null);
