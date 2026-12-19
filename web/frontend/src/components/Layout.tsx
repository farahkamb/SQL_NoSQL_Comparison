import { useState } from "react";
import { Outlet } from "react-router-dom";
import { Sidebar } from "@/components/Sidebar";
import { Header } from "@/components/Header";
import { ToastContainer } from "@/components/ToastContainer";

export function Layout() {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="circuit-bg flex min-h-screen w-full text-[#EAF2FA]">
      <Sidebar mobileOpen={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header onOpenMobile={() => setMobileOpen(true)} />
        <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-5 sm:px-6 lg:py-6">
          <Outlet />
        </main>
      </div>
      <ToastContainer />
    </div>
  );
}
