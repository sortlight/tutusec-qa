import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Component, lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { Button, buttonClass, Spinner } from "./components/ui";
import { Landing, SiteFooter, SiteHeader } from "./landing/Landing";
import { Docs, Privacy } from "./landing/Pages";
import { ConnectionProvider } from "./lib/connection";

const Workspace = lazy(() => import("./workspace/Shell"));
const queries = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 5_000, refetchOnWindowFocus: false } } });

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return <div role="alert" className="wrap py-24"><h1 className="text-3xl">This page stopped working</h1><p className="mt-3 mb-6 text-soft">Reload to continue. Your assessments are stored on the backend and are not affected.</p><Button onClick={() => location.reload()}>Reload</Button></div>;
  }
}

export const NotFound = () => (
  <div className="py-20"><h1 className="text-3xl">Page not found</h1><p className="mt-3 mb-6 text-soft">The address may be mistyped, or the item was deleted.</p><Link to="/" className={buttonClass("secondary")}>Go to the home page</Link></div>
);

export function App() {
  return (
    <Boundary>
      <QueryClientProvider client={queries}>
        <ConnectionProvider>
          <BrowserRouter>
            <Suspense fallback={<div className="wrap"><Spinner /></div>}>
              <Routes>
                <Route path="/" element={<Landing />} />
                <Route path="/docs" element={<Docs />} />
                <Route path="/privacy" element={<Privacy />} />
                <Route path="/app/*" element={<Workspace />} />
                <Route path="*" element={<><SiteHeader /><main className="wrap min-h-[60vh]"><NotFound /></main><SiteFooter /></>} />
              </Routes>
            </Suspense>
          </BrowserRouter>
        </ConnectionProvider>
      </QueryClientProvider>
    </Boundary>
  );
}
