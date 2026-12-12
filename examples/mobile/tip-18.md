# TIP-2 · Saved selector and layout

The Developer supplied these two blocks. The checked patch runner inserts the selector before 20%, updates the output association and replaces the grid columns. The sample starts at 15%.

```html
        <label class="chip">
          <input id="tip18" type="radio" name="tip" value="18">
          <span><b aria-hidden="true">✓</b>18%</span>
        </label>
```

```css
.choices {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
```
