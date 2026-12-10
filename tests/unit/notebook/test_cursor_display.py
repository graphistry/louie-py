"""Test cursor display functionality in notebooks."""

import sys
from unittest.mock import ANY, MagicMock, call, patch

import pandas as pd
import pytest

from louieai._client import Response
from louieai.notebook.cursor import Cursor


class TestCursorDisplay:
    """Test cursor display and representation."""

    def test_cursor_call_returns_self(self):
        """Test that calling cursor returns self, not Response."""
        # Create cursor with mock client
        mock_client = MagicMock()
        mock_response = Response(
            thread_id="test-thread",
            elements=[{"type": "TextElement", "content": "Test response"}],
        )
        mock_client.add_cell.return_value = mock_response

        cursor = Cursor(client=mock_client)

        # Call cursor
        result = cursor("test query")

        # Should return cursor itself, not Response
        assert result is cursor
        assert isinstance(result, Cursor)
        assert not isinstance(result, Response)

        # Should be able to access properties
        assert cursor.text == "Test response"
        assert len(cursor._history) == 1

    def test_repr_shows_useful_info(self):
        """Test __repr__ shows session status."""
        cursor = Cursor(client=MagicMock())

        # Initial state
        repr_str = repr(cursor)
        assert "LouieAI Notebook Interface" in repr_str
        assert "Session: Not started" in repr_str
        assert "History: 0 responses" in repr_str
        assert "Traces: Disabled" in repr_str

        # After a query
        mock_response = Response(
            thread_id="test-thread",
            elements=[
                {"type": "TextElement", "content": "Hello"},
                {"type": "DfElement", "table": MagicMock()},
            ],
        )
        cursor._history.append(mock_response)
        cursor._current_thread = "test-thread"

        repr_str = repr(cursor)
        assert "Session: Active" in repr_str
        assert "History: 1 responses" in repr_str
        assert "Latest: 1 text, 1 dataframe" in repr_str

    def test_repr_html_no_longer_shows_response_content(self):
        """Test _repr_html_ no longer shows response content to avoid double display."""
        cursor = Cursor(client=MagicMock())

        # Add a response
        mock_response = Response(
            thread_id="test-thread",
            elements=[
                {"type": "TextElement", "content": "Here is your song:\n\nLa la la!"}
            ],
        )
        cursor._history.append(mock_response)
        cursor._current_thread = "test-thread"

        html = cursor._repr_html_()

        # Check structure
        assert "<h4" in html
        assert "LouieAI Session" in html  # Changed from "Response"

        # Check content is NOT displayed (to avoid double display)
        assert "Here is your song:" not in html
        assert "La la la!" not in html

        # Check metadata IS still shown
        assert "Session:</b> Active" in html
        assert "History:</b> 1 responses" in html

    def test_repr_html_shows_session_info(self):
        """Test that _repr_html_ shows session information."""
        cursor = Cursor(client=MagicMock())

        # Add response with HTML-like content
        mock_response = Response(
            thread_id="test-thread",
            elements=[
                {"type": "TextElement", "content": "<script>alert('xss')</script>"}
            ],
        )
        cursor._history.append(mock_response)
        cursor._current_thread = "test-thread"

        html = cursor._repr_html_()

        # Should show session info but not content
        assert "Session:</b> Active" in html
        assert "Thread ID:</b> <code>test-thread</code>" in html
        # Content should NOT be displayed (no XSS risk from _repr_html_)
        assert "<script>" not in html
        assert "alert" not in html

    def test_repr_html_shows_dataframe_notice(self):
        """Test that dataframe availability is noted."""
        cursor = Cursor(client=MagicMock())

        # Add response with dataframe
        test_df = pd.DataFrame({"col": [1, 2, 3]})
        mock_response = Response(
            thread_id="test-thread",
            elements=[
                {"type": "TextElement", "content": "Here's your data:"},
                {"type": "DfElement", "table": test_df},
            ],
        )
        cursor._history.append(mock_response)

        html = cursor._repr_html_()

        # Should mention dataframe
        assert "dataframe(s) - access with" in html
        assert "lui.df" in html

    @pytest.mark.parametrize(
        ("upload_kind", "upload_input"),
        [
            ("dataframe", pd.DataFrame({"col": [1]})),
            ("image", "chart.png"),
            ("binary", "report.pdf"),
        ],
        ids=["dataframe", "image", "binary"],
    )
    @patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True)
    def test_fresh_cursor_displays_each_upload_once(
        self, _mock_in_jupyter, upload_kind, upload_input
    ):
        """Fresh cursors render upload responses through the response renderer."""
        mock_display = MagicMock()
        html_object = object()
        mock_html = MagicMock(return_value=html_object)
        response = Response(
            thread_id="test-thread",
            elements=[{"type": "TextElement", "content": f"{upload_kind} result"}],
        )
        client = MagicMock()
        client.upload_dataframe.return_value = response
        client.upload_image.return_value = response
        client.upload_binary.return_value = response

        with (
            patch.dict(
                sys.modules,
                {"IPython.display": MagicMock(HTML=mock_html, display=mock_display)},
            ),
            patch(
                "louieai.notebook.cursor._render_response_html",
                return_value=f"<div>{upload_kind} result</div>",
            ) as render_response,
        ):
            cursor = Cursor(client=client)
            cursor("analyze", upload_input)

        upload_method = getattr(client, f"upload_{upload_kind}")
        upload_method.assert_called_once()
        render_response.assert_called_once_with(response, client)
        mock_html.assert_called_once_with(f"<div>{upload_kind} result</div>")
        mock_display.assert_called_once_with(html_object, display_id=ANY)
        assert mock_display.call_args.kwargs["display_id"].startswith(
            "louie_response_test-thread_"
        )

    @patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True)
    def test_fresh_text_query_streams_once_without_response_display(
        self, _mock_in_jupyter
    ):
        """A fresh text query uses streaming and does not render a second copy."""
        client = MagicMock()
        cursor = Cursor(client=client)
        with (
            patch("louieai.notebook.streaming.stream_response") as stream_response,
            patch.object(cursor, "_display") as display_response,
        ):
            stream_response.return_value = {
                "dthread_id": "test-thread",
                "elements": [{"type": "TextElement", "content": "streamed"}],
            }
            cursor("first query")

        stream_response.assert_called_once()
        display_response.assert_not_called()

    @patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True)
    def test_text_queries_stream_around_multiple_uploads(self, _mock_in_jupyter):
        """Two texts stream, two uploads render, then a final text streams."""
        client = MagicMock()
        image_response = Response(
            thread_id="test-thread",
            elements=[{"type": "TextElement", "content": "image result"}],
        )
        binary_response = Response(
            thread_id="test-thread",
            elements=[{"type": "TextElement", "content": "binary result"}],
        )
        client.upload_image.return_value = image_response
        client.upload_binary.return_value = binary_response
        cursor = Cursor(client=client)
        mock_display = MagicMock()
        html_objects = [object(), object()]
        mock_html = MagicMock(side_effect=html_objects)
        with (
            patch.dict(
                sys.modules,
                {"IPython.display": MagicMock(HTML=mock_html, display=mock_display)},
            ),
            patch(
                "louieai.notebook.cursor._render_response_html",
                side_effect=["<div>image result</div>", "<div>binary result</div>"],
            ) as render_response,
            patch("louieai.notebook.streaming.stream_response") as stream_response,
            patch.object(cursor, "_display", wraps=cursor._display) as display_response,
        ):
            stream_response.return_value = {
                "dthread_id": "test-thread",
                "elements": [{"type": "TextElement", "content": "streamed"}],
            }
            cursor("first query")
            cursor("second query")
            cursor("image upload", "chart.png")
            cursor("binary upload", "report.pdf")
            cursor("last query")

        assert [
            stream_call.kwargs["prompt"]
            for stream_call in stream_response.call_args_list
        ] == [
            "first query",
            "second query",
            "last query",
        ]
        assert display_response.call_args_list == [
            call(image_response),
            call(binary_response),
        ]
        assert render_response.call_args_list == [
            call(image_response, client),
            call(binary_response, client),
        ]
        assert mock_html.call_args_list == [
            call("<div>image result</div>"),
            call("<div>binary result</div>"),
        ]
        assert mock_display.call_args_list == [
            call(html_objects[0], display_id=ANY),
            call(html_objects[1], display_id=ANY),
        ]

    @pytest.mark.parametrize(
        ("upload_kind", "upload_input"),
        [
            (None, None),
            ("dataframe", pd.DataFrame({"col": [1]})),
            ("image", "chart.png"),
            ("binary", "report.pdf"),
        ],
        ids=["text", "dataframe", "image", "binary"],
    )
    @patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True)
    def test_display_false_suppresses_text_and_upload_output(
        self, _mock_in_jupyter, upload_kind, upload_input
    ):
        """display=False routes text away from streaming and suppresses uploads."""
        client = MagicMock()
        response = Response(
            thread_id="test-thread",
            elements=[{"type": "TextElement", "content": "hidden"}],
        )
        client.upload_dataframe.return_value = response
        client.upload_image.return_value = response
        client.upload_binary.return_value = response
        cursor = Cursor(client=client)
        with (
            patch("louieai.notebook.streaming.stream_response") as stream_response,
            patch.object(cursor, "_display") as display_response,
        ):
            if upload_kind is not None:
                cursor("hidden", upload_input, display=False)
            else:
                cursor("hidden", display=False)

            stream_response.assert_not_called()
            display_response.assert_not_called()
            if upload_kind is None:
                client.add_cell.assert_called_once()
            else:
                getattr(client, f"upload_{upload_kind}").assert_called_once()

            stream_response.reset_mock()
            display_response.reset_mock()
            cursor("visible query")

            stream_response.assert_called_once()
            assert stream_response.call_args.kwargs["prompt"] == "visible query"
            display_response.assert_not_called()

    @pytest.mark.parametrize(
        ("upload_kind", "upload_input"),
        [
            (None, None),
            ("dataframe", pd.DataFrame({"col": [1]})),
            ("image", "chart.png"),
            ("binary", "report.pdf"),
        ],
        ids=["text", "dataframe", "image", "binary"],
    )
    @patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=False)
    def test_outside_jupyter_never_displays_text_or_upload(
        self, _mock_in_jupyter, upload_kind, upload_input
    ):
        """Text and upload responses remain undisplayed outside Jupyter."""
        client = MagicMock()
        response = Response(
            thread_id="test-thread",
            elements=[{"type": "TextElement", "content": "result"}],
        )
        client.upload_dataframe.return_value = response
        client.upload_image.return_value = response
        client.upload_binary.return_value = response
        cursor = Cursor(client=client)
        with (
            patch("louieai.notebook.streaming.stream_response") as stream_response,
            patch.object(cursor, "_display") as display_response,
        ):
            if upload_kind is not None:
                cursor("analyze", upload_input)
            else:
                cursor("query")

        stream_response.assert_not_called()
        display_response.assert_not_called()
        if upload_kind is None:
            client.add_cell.assert_called_once()
        else:
            getattr(client, f"upload_{upload_kind}").assert_called_once()

    def test_display_handles_missing_ipython(self):
        """Test that missing IPython doesn't break display."""
        cursor = Cursor(client=MagicMock())
        mock_response = Response(
            thread_id="test-thread",
            elements=[{"type": "TextElement", "content": "Test"}],
        )

        # Remove IPython from modules
        ipython_backup = sys.modules.get("IPython")
        if "IPython" in sys.modules:
            del sys.modules["IPython"]

        try:
            # Should not raise
            cursor._display(mock_response)
        finally:
            # Restore IPython
            if ipython_backup:
                sys.modules["IPython"] = ipython_backup

    def test_cursor_properties_after_call(self):
        """Test that cursor properties work after calling."""
        mock_client = MagicMock()
        mock_client.server_url = "https://den.louie.ai"
        test_df = pd.DataFrame({"data": [1, 2, 3]})
        mock_response = Response(
            thread_id="test-thread-123",
            elements=[
                {"type": "TextElement", "content": "Song lyrics here"},
                {"type": "DfElement", "table": test_df},
            ],
        )
        mock_client.add_cell.return_value = mock_response

        cursor = Cursor(client=mock_client)
        result = cursor("sing me a song")

        # Check we can access properties on returned cursor
        assert result.text == "Song lyrics here"
        assert result.texts == ["Song lyrics here"]
        assert len(result.dfs) == 1
        assert result.df is not None

        # Check thread properties
        assert result.thread_id == "test-thread-123"
        assert result.url == "https://den.louie.ai/?dthread=test-thread-123"
