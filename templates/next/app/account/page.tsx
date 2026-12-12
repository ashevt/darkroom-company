import Script from "next/script";
import { Account } from "@/components/workspace";

export default function AccountPage() {
  return <>
    <Account />
    <Script src="/account/account.js" type="module" />
  </>;
}
