import { Suspense } from "react";
import AdminApp from "./AdminApp";

export default function Page() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-navy">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-gold border-t-transparent" aria-label="Loading" />
        </div>
      }
    >
      <AdminApp />
    </Suspense>
  );
}
