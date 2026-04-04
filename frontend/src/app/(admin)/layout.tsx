import { Sidebar } from "@/components/layout/Sidebar";
import { Header } from "@/components/layout/Header";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen bg-background">
      {/* Admin Sidebar */}
      <div className="hidden md:flex">
        <Sidebar variant="admin" />
      </div>

      {/* Main content */}
      <div className="flex flex-1 flex-col md:ml-64">
        <Header title="Administration" />
        <main className="flex-1 p-4 md:p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
