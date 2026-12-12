import { cn } from "@/lib/utils"
import { LoaderCircle } from "lucide-react"

/** A loader beside the text that says what loads: hidden from screen readers, unless given a label of its own. */
function Spinner({ className, ...props }: React.ComponentProps<"svg">) {
  const labelled = !!props["aria-label"]
  return (
    <LoaderCircle
      data-slot="spinner"
      role={labelled ? "status" : undefined}
      aria-hidden={labelled ? undefined : true}
      className={cn("size-4 animate-spin", className)}
      {...props}
    />
  )
}

export { Spinner }
