import json
import subprocess
import unittest
from unittest import mock

from _path import SCRIPTS  # noqa: F401
from wr import collect, ghapi
from wr.ghapi import ReadOnlyViolation, check_call, check_graphql_document

GQL = ["api", "graphql", "--input", "-"]


def body(query, **extra):
    return json.dumps(dict({"query": query, "variables": {}}, **extra))


class GraphQLGuardTests(unittest.TestCase):
    def ok(self, doc):
        check_graphql_document(doc)

    def bad(self, doc):
        with self.assertRaises(ReadOnlyViolation, msg=repr(doc)):
            check_graphql_document(doc)

    def test_real_queries_pass(self):
        for q in (collect.REPO_QUERY, collect.CONTRIB_QUERY, collect.SEARCH_QUERY % "__typename",
                  collect.SEARCH_QUERY % collect.PR_FIELDS, "{ viewer { login } }", "query { viewer { login } }"):
            self.ok(q)

    def test_mutation_and_subscription_are_refused(self):
        self.bad('mutation { addStar(input: {starrableId: "x"}) { clientMutationId } }')
        self.bad("subscription { x }")
        self.bad("mutation Q($a: ID!) { x }")
        self.bad("{ a } mutation { b }")
        self.bad("query { a } mutation { b }")
        self.bad("query A { a } query B { b }")
        self.bad("query { a mutation }")  # the keyword is refused anywhere it appears as a name

    def test_comments_strings_and_unicode_cannot_hide_a_keyword(self):
        self.bad("# query\nmutation { x }")
        self.bad('query { a(s: "}") } mutation { x }')
        self.bad('query { a(s: "\\"") } mutation { x }')
        self.bad('query { a(s: """ } """) } mutation { x }')
        self.bad("query { a } # }\nmutation { x }")
        self.bad("query { a } mutation { x }")
        self.bad("query { a } ​mutation { x }")
        self.bad("query { a(s: \"café\") }")
        self.bad("﻿mutation { x }")
        self.bad("ｍutation { x }")  # full-width m
        self.bad("MUTATION { x }")
        self.bad("muta\\u0074ion { x }")
        self.bad('query { a(s: "unterminated) }')

    def test_other_shapes_are_refused(self):
        for doc in ("", "   ", "fragment F on X { a }", "query", "query { a", "query { a } }", "{ a }}", "query { a } extra",
                    "query ( { a }", "schema { query: Q }", None, 5):
            self.bad(doc)

    def test_strings_with_the_word_inside_are_harmless(self):
        self.ok('query { search(query: "fix mutation bug", type: ISSUE) { issueCount } }')
        self.ok('query { a(s: """a block string with # and { and mutation""") }')


class CallGuardTests(unittest.TestCase):
    def test_allowed_calls(self):
        check_call(["api", "user"])
        check_call(["api", "user/repos?affiliation=owner,collaborator&per_page=100&sort=pushed", "--paginate"])
        check_call(["api", "user", "-i"])
        check_call(GQL, body("{ viewer { login } }"))

    def test_only_the_api_subcommand_runs(self):
        for args in ([], ["repo", "delete", "a/b"], ["auth", "status"], ["auth", "token"], ["gist", "create"], ["issue", "create"],
                     ["pr", "merge", "1"], ["secret", "set", "X"], ["extension", "install", "x"], ["alias", "set", "a", "b"],
                     ["api-x", "user"], ["API", "user"], [" api", "user"]):
            with self.assertRaises(ReadOnlyViolation, msg=args):
                check_call(args)

    def test_rest_must_be_get(self):
        for args in (["api", "-X", "DELETE", "repos/a/b"], ["api", "repos/a/b", "-X", "POST"], ["api", "repos/a/b", "--method", "PUT"],
                     ["api", "repos/a/b", "-f", "x=1"], ["api", "repos/a/b", "-F", "x=1"], ["api", "repos/a/b", "--field", "x=1"],
                     ["api", "repos/a/b", "--raw-field", "x=1"], ["api", "repos/a/b", "--input", "-"],
                     ["api", "--method=DELETE", "repos/a/b"], ["api", "repos/a/b", "-XPOST"], ["api", "repos/a/b", "-H", "X-HTTP-Method-Override: DELETE"],
                     ["api", "repos/a/b", "--hostname", "evil.example"], ["api", "https://evil.example/x"], ["api", "//evil.example/x"],
                     ["api", "repos/../../x"], ["api", "graphql"], ["api", "/graphql"], ["api", "GRAPHQL?x=1"], ["api", "-i", "user"],
                     ["api", "user", "--jq", ".x"], ["api"], ["api", "user;rm -rf /"], ["api", "user with space"], ["api", "user\nx"]):
            with self.assertRaises(ReadOnlyViolation, msg=args):
                check_call(args)

    def test_rest_takes_no_body(self):
        with self.assertRaises(ReadOnlyViolation):
            check_call(["api", "user"], "{}")

    def test_graphql_shape_is_fixed(self):
        good = body("{ a }")
        for args in (["api", "graphql"], ["api", "graphql", "--input", "x.json"], ["api", "graphql", "-f", "query=mutation{x}"],
                     ["api", "graphql", "--input", "-", "--method", "POST"], ["api", "graphql", "--input", "-", "-f", "a=b"]):
            with self.assertRaises(ReadOnlyViolation, msg=args):
                check_call(args, good)

    def test_graphql_body_is_checked(self):
        for stdin in ("not json", "[]", body("mutation { x }"), body("{ a }", operationName="m"), json.dumps({"variables": {}}),
                      json.dumps({"query": ["{ a }"]}), None):
            with self.assertRaises(ReadOnlyViolation, msg=stdin):
                check_call(GQL, stdin)

    def test_violation_happens_before_any_process_starts(self):
        with mock.patch.object(subprocess, "run", side_effect=AssertionError("a process was started")), \
                mock.patch.object(subprocess, "Popen", side_effect=AssertionError("a process was started")):
            for call in (lambda: ghapi.run(["repo", "delete", "a/b"]),
                         lambda: ghapi.run(["api", "-X", "POST", "repos/a/b/issues"]),
                         lambda: ghapi.graphql("mutation { x }"),
                         lambda: ghapi.graphql("query { a } mutation { b }"),
                         lambda: ghapi.rest("../x")):
                with self.assertRaises(ReadOnlyViolation):
                    call()

    def test_messages_do_not_echo_the_document(self):
        try:
            ghapi.graphql('mutation { secretrepo(name: "acme/private-thing") }')
        except ReadOnlyViolation as e:
            self.assertNotIn("acme", str(e))
            self.assertNotIn("private-thing", str(e))

    def test_error_is_a_gh_error(self):
        self.assertTrue(issubclass(ReadOnlyViolation, ghapi.GhError))


if __name__ == "__main__":
    unittest.main()
