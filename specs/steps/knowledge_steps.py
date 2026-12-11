from . import given, when, then
from .access_steps import invite


@given("capture already contains authorized source S at revision R with receipt date and verification status")
def accepted_source(w):
    w.local_product(); w.payload={"title":"December kickoff","text":"Use a synthetic amount of 350.","source_id":"source-S","version":"R"}
    w.first=w.endpoint("POST","knowledge/meetings",data=w.payload)
    w.first=w.git_merge_meeting(w.first)
    assert w.first["received"] and w.first["verification"]=="reported by source"


@when("the team processes S at R again on request")
def replay(w):
    w.reply=w.endpoint("POST","knowledge/meetings",data=w.payload)


@then("one record retains its provenance and accessible link and can be found through its card")
def indexed(w):
    records=w.endpoint("GET","knowledge/meetings")
    assert len(records)==1 and w.reply==w.first==records[0]
    assert w.request("GET",w.reply["source_url"])==w.payload["text"]
    assert "Founder submission" in w.request("GET",w.reply["card_url"])
    assert w.endpoint("GET","knowledge/context?q=kickoff")[0]["revision"]==w.first["revision"]


@given("the founder opened A and sent the PM transcript text authorized for A without timestamps")
def founder(w):
    w.local_product(); invite(w,"lena",w.x,"owner")
    w.payload={"title":"Kickoff","text":"Use the new rate.\n\nCould we export PDF next?","source_id":"call"}
    w.first=w.endpoint("POST","knowledge/meetings",data=w.payload)


@when("the PM confirms capture of the meeting")
def merge(w):
    w.reply=w.git_merge_meeting(w.first)


@then("a fresh member finds the card from A's root guide and checks a conclusion by paragraph number")
def navigate(w):
    pin=w.reply["commit"]; documents="knowledge/files/"+pin+"/"
    for path,connection in (("AGENTS.md","knowledge/AGENTS.md"),("knowledge/AGENTS.md","02_index/cards/AGENTS.md"),
                            ("knowledge/02_index/cards/AGENTS.md","call.md"),(w.reply["card_path"],"#p2")):
        assert connection in w.endpoint("GET",documents+path,person="lena")
    numbered="knowledge/01_capture/meetings/call/"+w.reply["revision"]+".md"
    assert "PDF" in w.endpoint("GET",documents+numbered,person="lena").split('id="p2"')[1]


@given("a card cites paragraph 8 of R1 and the speaker corrected an amount in R2")
def correction(w):
    w.local_product()
    w.payload={"title":"Correction","text":"\n\n".join(["Opening"]*7+["Amount 300."]),
               "source_id":"call","version":"R1","conclusions":[{"kind":"observation","text":"Amount 300.","paragraph":8}]}
    w.first=w.git_merge_meeting(w.endpoint("POST","knowledge/meetings",data=w.payload))


@when("the PM accepts the corrected text of the same meeting")
def corrected(w):
    payload={**w.payload,"version":"R2","previous":w.first["revision"],"text":w.payload["text"].replace("300","350"),
             "conclusions":[{"kind":"observation","text":"Amount 350.","paragraph":8}]}
    w.reply=w.git_merge_meeting(w.endpoint("POST","knowledge/meetings",data=payload))


@then("the current card cites the corrected amount in R2 and the earlier link still opens paragraph 8 of R1")
def both_versions(w):
    assert "350" in w.request("GET",w.reply["card_url"]) and "#p8" in w.request("GET",w.reply["card_url"])
    assert w.request("GET",w.first["source_url"]).split("\n\n")[7]=="Amount 300."
    assert w.reply["previous"]==w.first["revision"] and w.reply["revision"]!=w.first["revision"]


@given("only two A members may read the original, a summary is approved for team A, and nothing is approved for B")
def restricted(w):
    w.local_product(); invite(w,"lena",w.x,"owner"); invite(w,"ira",w.x,"owner")
    w.payload={"title":"Restricted terms","text":"Nonpublic revenue 4000.","source_id":"notes","readers":["owner","lena"],
               "approved_summary":"Discussed contract."}


@when("the PM captures the meeting on behalf of one of those two members")
def restricted_capture(w):
    w.reply=w.git_merge_meeting(w.endpoint("POST","knowledge/meetings",data=w.payload,person="lena"))


@then("A's repository contains the permitted summary and only the original two members can read the transcript")
def permissions(w):
    archived=w.product.git("archive","--format=tar",w.reply["published_commit"]).stdout
    assert b"Discussed contract." in archived and b"Nonpublic revenue" not in archived
    for person in ("owner","lena"):
        assert "Nonpublic revenue" in w.request("GET",w.reply["source_url"],person=person)
    w.request("GET",w.reply["source_url"],person="ira",status=404)


@then("neither B's repository nor the shared factory journal contains excerpts or meeting links")
def no_transfer(w):
    from factory.local_product_git import LocalProductGit
    from factory.practices import Practices
    z=LocalProductGit(w.area/"products",(w.b,w.z)); z_repo=z.repository(w.b,w.z)
    archive=z.git("archive","--format=tar",z.head(z_repo,"main")).stdout
    assert b"Discussed contract." not in archive and b"/meetings/" not in archive
    assert w.endpoint("GET","knowledge/meetings",project=w.z,person="partner")==[]
    assert Practices(w.db,w.b,w.z).shared()==[]


@given("company A holds a private document and a separately approved description of a method")
def share_method(w):
    restricted(w); restricted_capture(w)
    w.grant=w.endpoint("POST","knowledge/practices/share",data={"title":"Compare two exports","method":"Reopen the file and compare the fields.","recipient_company":w.b,"request_key":"share","approve_for_destination":True})


@when("a member of B opens the method through the shared index")
def read(w):
    index=w.endpoint("GET","knowledge/practices",project=w.z,person="partner")["received"]
    assert [item["id"] for item in index]==[w.grant["id"]]
    w.shared=w.endpoint("GET","knowledge/practices/shared/"+w.grant["id"],project=w.z,person="partner")


@then("the method is accessible without private material, user IDs or secrets from A")
def safe(w):
    assert w.shared["method"]=="Reopen the file and compare the fields."
    assert set(w.shared)=={"id","title","method","approved_at","revision"}
    assert not any(word in str(w.shared) for word in (w.x,w.a,"Nonpublic","Discussed contract","owner"))


@given("a source and card exist and the owner authorized adoption in a project")
def practice(w):
    accepted_source(w)
    w.evidence={"docs/contract.md":"Confirm each source against its retained revision.\n",
                "specs/sources.feature":"Feature: Versioned sources\n  Scenario: Open a saved revision\n    Given an accepted source\n    When I open its retained version\n    Then I see the original body\n"}
    base=w.product.head(w.repo,"main")
    w.adopt_revision=w.product.change(w.repo,"main",base,w.evidence,"Adopt traceable sources","adopted")


@when("the team records the adoption")
def adopt(w):
    w.adoption=w.endpoint("POST","knowledge/practices/adoptions",data={"source_id":w.first["source_id"],"source_revision":w.first["revision"],
        "request_key":"apply","revision":w.adopt_revision,"changed_path":"docs/contract.md","verification_path":"specs/sources.feature",
        "result":"Pass. Opened the original and compared its stored body with the fixture."})


@then("it links to the concrete project change and its verification result")
def proven(w):
    entry=w.endpoint("GET","knowledge/practices")["adoptions"][0]
    assert entry["id"]==w.adoption["id"] and entry["revision"]==w.adopt_revision
    assert entry["verified_by"]=="owner" and entry["result"].startswith("Pass.")
    assert w.request("GET",entry["source_card"])
    assert all(w.product.read(w.repo,entry["revision"])[entry[key]]==w.evidence[entry[key]] for key in ("changed_path","verification_path"))
